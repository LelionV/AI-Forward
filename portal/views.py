import csv
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import staff_required, superuser_required
from accounts.models import StudentProfile
from core import notifications
from core.models import ContactMessage, CorporateInquiry, NotificationConfig, SiteSettings
from core.utils import redirect_back
from learning.models import Certificate, Enrollment
from organisations.models import Organisation
from payments import daraja
from payments import services as mpesa
from payments.conf import get_config
from payments.forms import MpesaConfigForm, SimulateForm
from payments.models import MpesaConfig, MpesaTransaction
from services.forms import ServiceForm, UnitFormSet
from services.models import Service

from .forms import NotificationConfigForm, SiteSettingsForm


def _paginate(request, queryset, per_page=25):
    return Paginator(queryset, per_page).get_page(request.GET.get("page"))


# ---------------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------------
@staff_required
def overview(request):
    profiles = StudentProfile.objects.all()
    enrollments = Enrollment.objects.all()
    outstanding = enrollments.filter(
        status__in=[Enrollment.Status.PENDING, Enrollment.Status.ACTIVE, Enrollment.Status.COMPLETED],
        payment_status__in=[Enrollment.PaymentStatus.UNPAID, Enrollment.PaymentStatus.SUBMITTED,
                            Enrollment.PaymentStatus.PARTIAL],
    )

    stats = {
        "learners": profiles.count(),
        "pending_students": profiles.filter(status=StudentProfile.Status.PENDING).count(),
        "active_enrollments": enrollments.filter(status=Enrollment.Status.ACTIVE).count(),
        "pending_enrollments": enrollments.filter(status=Enrollment.Status.PENDING).count(),
        "revenue": enrollments.aggregate(t=Sum("amount_paid"))["t"] or 0,
        "outstanding": outstanding.aggregate(t=Sum(F("amount_due") - F("amount_paid")))["t"] or 0,
        "unmatched_mpesa": MpesaTransaction.objects.filter(status__in=MpesaTransaction.NEEDS_REVIEW).count(),
        "certificates": Certificate.objects.filter(is_revoked=False).count(),
        "services": Service.objects.filter(is_active=True).count(),
        "organisations": Organisation.objects.filter(status=Organisation.Status.APPROVED).count(),
    }

    # Registrations per month for the last six months
    six_months_ago = (timezone.now() - timedelta(days=183)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    monthly = list(
        profiles.filter(created_at__gte=six_months_ago).annotate(month=TruncMonth("created_at"))
        .values("month").annotate(total=Count("id")).order_by("month")
    )
    peak = max((m["total"] for m in monthly), default=0) or 1
    for m in monthly:
        m["pct"] = round(m["total"] * 100 / peak)

    by_service = list(
        Service.objects.annotate(
            total=Count("enrollments", filter=~Q(enrollments__status__in=["rejected", "cancelled"]))
        ).filter(is_active=True).order_by("category__order", "order").values("code", "title", "total")
    )
    service_peak = max((s["total"] for s in by_service), default=0) or 1
    for s in by_service:
        s["pct"] = round(s["total"] * 100 / service_peak)

    return render(request, "portal/overview.html", {
        "section": "overview",
        "stats": stats,
        "monthly": monthly,
        "by_service": by_service,
        "recent_students": profiles.select_related("user").order_by("-created_at")[:6],
        "payments_to_confirm": enrollments.filter(payment_status=Enrollment.PaymentStatus.SUBMITTED)
        .select_related("student", "service")[:6],
        "awaiting_certificate": [
            e for e in enrollments.filter(status=Enrollment.Status.COMPLETED, certificate__isnull=True)
            .select_related("student", "service")[:20] if e.is_paid
        ][:6],
    })


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------
@staff_required
def student_list(request):
    qs = StudentProfile.objects.select_related("user").annotate(enrol_count=Count("user__enrollments")).order_by("-created_at")
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    kind = request.GET.get("kind", "")
    if q:
        qs = qs.filter(
            Q(student_id__icontains=q) | Q(user__full_name__icontains=q) | Q(user__email__icontains=q)
            | Q(user__phone__icontains=q) | Q(city__icontains=q)
        )
    if status:
        qs = qs.filter(status=status)
    if kind == "employee":
        qs = qs.filter(user__employee_profile__isnull=False)
    elif kind == "individual":
        qs = qs.filter(user__employee_profile__isnull=True)

    if request.GET.get("export") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="students_{timezone.localdate():%Y%m%d}.csv"'
        writer = csv.writer(response)
        writer.writerow(["Student ID", "Name", "Email", "Phone", "Country", "City", "Background", "Mode", "Status", "Registered"])
        for p in qs:
            writer.writerow([p.student_id, p.user.full_name, p.user.email, p.user.phone, p.country, p.city,
                             p.get_background_display(), p.get_preferred_mode_display(), p.get_status_display(),
                             timezone.localtime(p.created_at).strftime("%Y-%m-%d %H:%M")])
        return response

    return render(request, "portal/student_list.html", {
        "section": "students", "page": _paginate(request, qs), "q": q, "status": status, "kind": kind,
        "statuses": StudentProfile.Status.choices,
    })


@staff_required
def student_detail(request, pk):
    profile = get_object_or_404(StudentProfile.objects.select_related("user", "reviewed_by"), pk=pk)
    enrollments = profile.user.enrollments.select_related("service", "certificate").prefetch_related("progress", "service__units")
    return render(request, "portal/student_detail.html", {
        "section": "students", "profile": profile, "enrollments": enrollments,
        "employee": getattr(profile.user, "employee_profile", None),
    })


STUDENT_ACTIONS = {
    "approve": StudentProfile.Status.APPROVED,
    "reinstate": StudentProfile.Status.APPROVED,
    "reject": StudentProfile.Status.REJECTED,
    "suspend": StudentProfile.Status.SUSPENDED,
}


def _apply_student_action(request, profile, action, note, activate_enrollments):
    status = STUDENT_ACTIONS[action]
    with transaction.atomic():
        profile.set_status(status, request.user, note)
        profile.user.is_active = status != StudentProfile.Status.SUSPENDED
        profile.user.save(update_fields=["is_active"])
        if status == StudentProfile.Status.APPROVED and activate_enrollments:
            for enrollment in profile.user.enrollments.filter(status=Enrollment.Status.PENDING):
                enrollment.approve()
    notifications.student_status_changed(profile, request)


@require_POST
@staff_required
def student_action(request, pk):
    profile = get_object_or_404(StudentProfile, pk=pk)
    action = request.POST.get("action")
    if action not in STUDENT_ACTIONS:
        messages.error(request, "Unknown action.")
        return redirect("portal:student_detail", pk=pk)
    _apply_student_action(request, profile, action, request.POST.get("note", "").strip(),
                          request.POST.get("activate_enrollments") == "on")
    messages.success(request, f"{profile.user.full_name} is now {profile.get_status_display().lower()}.")
    return redirect_back(request, "portal:student_detail", pk=pk)


@require_POST
@staff_required
def student_bulk(request):
    action = request.POST.get("action")
    ids = request.POST.getlist("ids")
    if action not in ("approve", "reject") or not ids:
        messages.error(request, "Select at least one student and an action.")
        return redirect("portal:students")
    count = 0
    for profile in StudentProfile.objects.filter(pk__in=ids).select_related("user"):
        if profile.status != STUDENT_ACTIONS[action]:
            _apply_student_action(request, profile, action, "", activate_enrollments=True)
            count += 1
    messages.success(request, f"{count} student(s) {'approved' if action == 'approve' else 'rejected'}.")
    return redirect_back(request, "portal:students")


# ---------------------------------------------------------------------------
# Services
# ---------------------------------------------------------------------------
@staff_required
def service_list(request):
    services = Service.objects.select_related("category").annotate(
        unit_total=Count("units", distinct=True),
        enrol_total=Count("enrollments", distinct=True, filter=~Q(enrollments__status__in=["rejected", "cancelled"])),
    ).order_by("category__order", "order", "title")
    status = request.GET.get("status", "")
    if status == "active":
        services = services.filter(is_active=True)
    elif status == "inactive":
        services = services.filter(is_active=False)
    return render(request, "portal/service_list.html", {"section": "services", "services": services, "status": status})


def _service_form(request, service=None):
    form = ServiceForm(request.POST or None, request.FILES or None, instance=service)
    formset = UnitFormSet(request.POST or None, instance=service or Service(), prefix="units")
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        with transaction.atomic():
            service = form.save()
            formset.instance = service
            formset.save()
        messages.success(request, f"{service.title} saved.")
        if "save_continue" in request.POST:
            return redirect("portal:service_edit", pk=service.pk)
        return redirect("portal:services")
    return render(request, "portal/service_form.html", {
        "section": "services", "form": form, "formset": formset, "service": service,
    })


@staff_required
def service_create(request):
    return _service_form(request)


@staff_required
def service_edit(request, pk):
    return _service_form(request, get_object_or_404(Service, pk=pk))


@require_POST
@staff_required
def service_toggle(request, pk):
    service = get_object_or_404(Service, pk=pk)
    field = request.POST.get("field", "is_active")
    if field not in ("is_active", "accepts_enrolment", "is_featured"):
        field = "is_active"
    setattr(service, field, not getattr(service, field))
    service.save(update_fields=[field, "updated_at"])
    messages.success(request, f"{service.title} updated.")
    return redirect_back(request, "portal:services")


@staff_required
def service_delete(request, pk):
    service = get_object_or_404(Service, pk=pk)
    has_enrollments = service.enrollments.exists()
    if request.method == "POST":
        if has_enrollments:
            messages.error(request, "This service has enrolments, so it was deactivated instead of deleted.")
            service.is_active = False
            service.save(update_fields=["is_active", "updated_at"])
        else:
            title = service.title
            service.delete()
            messages.success(request, f"{title} deleted.")
        return redirect("portal:services")
    return render(request, "portal/service_confirm_delete.html", {
        "section": "services", "service": service, "has_enrollments": has_enrollments,
    })


# ---------------------------------------------------------------------------
# Enrolments & payments
# ---------------------------------------------------------------------------
@staff_required
def enrollment_list(request):
    qs = Enrollment.objects.select_related("student", "student__student_profile", "service", "organisation", "certificate") \
        .prefetch_related("progress", "service__units")
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    payment = request.GET.get("payment", "")
    service = request.GET.get("service", "")
    if q:
        qs = qs.filter(
            Q(student__full_name__icontains=q) | Q(student__email__icontains=q)
            | Q(student__student_profile__student_id__icontains=q) | Q(payment_reference__icontains=q)
        )
    if status:
        qs = qs.filter(status=status)
    if payment:
        qs = qs.filter(payment_status=payment)
    if service:
        qs = qs.filter(service_id=service)
    if request.GET.get("ready") == "1":
        qs = qs.filter(status=Enrollment.Status.COMPLETED, certificate__isnull=True)
    return render(request, "portal/enrollment_list.html", {
        "section": "enrollments", "page": _paginate(request, qs), "q": q, "status": status, "payment": payment,
        "service": service, "statuses": Enrollment.Status.choices, "payments": Enrollment.PaymentStatus.choices,
        "services": Service.objects.all(),
    })


@require_POST
@staff_required
def enrollment_action(request, pk):
    enrollment = get_object_or_404(Enrollment.objects.select_related("student", "service"), pk=pk)
    action = request.POST.get("action")
    note = request.POST.get("note", "").strip()

    if action == "approve":
        profile = getattr(enrollment.student, "student_profile", None)
        if profile and not profile.is_approved:
            messages.error(request, "Approve the student's account before activating their enrolment.")
            return redirect_back(request, "portal:enrollments")
        enrollment.admin_note = note or enrollment.admin_note
        enrollment.save(update_fields=["admin_note"])
        enrollment.approve()
        notifications.enrollment_status_changed(enrollment, request)
        messages.success(request, f"Enrolment activated for {enrollment.student.full_name}.")
    elif action in ("reject", "cancel"):
        enrollment.status = Enrollment.Status.REJECTED if action == "reject" else Enrollment.Status.CANCELLED
        enrollment.admin_note = note
        enrollment.save(update_fields=["status", "admin_note"])
        notifications.enrollment_status_changed(enrollment, request)
        messages.success(request, f"Enrolment {enrollment.get_status_display().lower()}.")
    elif action == "confirm_payment":
        enrollment.confirm_payment(request.user)
        notifications.payment_confirmed(enrollment, request)
        messages.success(request, f"Payment confirmed for {enrollment.student.full_name}.")
    elif action == "waive_payment":
        enrollment.confirm_payment(request.user, waived=True)
        messages.success(request, "Fee waived / marked as sponsored.")
    elif action == "reject_payment":
        enrollment.payment_status = Enrollment.PaymentStatus.UNPAID
        enrollment.admin_note = note or "The payment reference could not be verified. Please resubmit."
        enrollment.save(update_fields=["payment_status", "admin_note"])
        notifications.payment_rejected(enrollment, request)
        messages.success(request, "Payment marked as not received; the learner can resubmit.")
    elif action == "mark_completed":
        enrollment.status = Enrollment.Status.COMPLETED
        enrollment.completed_at = timezone.now()
        enrollment.save(update_fields=["status", "completed_at"])
        messages.success(request, "Enrolment marked as completed.")
    elif action == "issue_certificate":
        if enrollment.has_certificate:
            messages.info(request, "A certificate already exists for this enrolment.")
        elif not enrollment.is_paid:
            messages.error(request, "Confirm or waive payment before issuing a certificate.")
        else:
            if enrollment.status != Enrollment.Status.COMPLETED:
                enrollment.status = Enrollment.Status.COMPLETED
                enrollment.completed_at = enrollment.completed_at or timezone.now()
                enrollment.save(update_fields=["status", "completed_at"])
            certificate = Certificate.objects.create(
                enrollment=enrollment, issued_by=request.user, grade=request.POST.get("grade", "").strip()
            )
            notifications.certificate_issued(certificate, request)
            messages.success(request, f"Certificate {certificate.certificate_id} issued.")
    else:
        messages.error(request, "Unknown action.")
    return redirect_back(request, "portal:enrollments")


# ---------------------------------------------------------------------------
# Certificates
# ---------------------------------------------------------------------------
@staff_required
def certificate_list(request):
    qs = Certificate.objects.select_related("enrollment__student__student_profile", "enrollment__service", "issued_by")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(
            Q(certificate_id__icontains=q) | Q(enrollment__student__full_name__icontains=q)
            | Q(enrollment__student__student_profile__student_id__icontains=q)
        )
    return render(request, "portal/certificate_list.html", {"section": "certificates", "page": _paginate(request, qs), "q": q})


@require_POST
@staff_required
def certificate_action(request, pk):
    certificate = get_object_or_404(Certificate, pk=pk)
    if request.POST.get("action") == "revoke":
        certificate.is_revoked = True
        certificate.revoked_reason = request.POST.get("reason", "").strip() or "Revoked by administrator"
        messages.success(request, f"{certificate.certificate_id} revoked. Verification will now show it as invalid.")
    else:
        certificate.is_revoked = False
        certificate.revoked_reason = ""
        messages.success(request, f"{certificate.certificate_id} restored.")
    certificate.save(update_fields=["is_revoked", "revoked_reason"])
    return redirect_back(request, "portal:certificates")


# ---------------------------------------------------------------------------
# Organisations
# ---------------------------------------------------------------------------
@staff_required
def organisation_list(request):
    qs = Organisation.objects.select_related("coordinator").annotate(
        employee_total=Count("employees", distinct=True), enrol_total=Count("enrollments", distinct=True)
    ).order_by("status", "name")
    status = request.GET.get("status", "")
    if status:
        qs = qs.filter(status=status)
    return render(request, "portal/organisation_list.html", {
        "section": "organisations", "organisations": qs, "status": status, "statuses": Organisation.Status.choices,
    })


@staff_required
def organisation_detail(request, pk):
    organisation = get_object_or_404(Organisation.objects.select_related("coordinator"), pk=pk)
    employees = organisation.employees.select_related("user", "user__student_profile")
    enrollments = organisation.enrollments.select_related("student", "service", "certificate").prefetch_related(
        "progress", "service__units"
    )
    return render(request, "portal/organisation_detail.html", {
        "section": "organisations", "organisation": organisation, "employees": employees, "enrollments": enrollments,
    })


@require_POST
@staff_required
def organisation_action(request, pk):
    organisation = get_object_or_404(Organisation, pk=pk)
    action = request.POST.get("action")
    status = {"approve": Organisation.Status.APPROVED, "reject": Organisation.Status.REJECTED}.get(action)
    if not status:
        messages.error(request, "Unknown action.")
    else:
        organisation.set_status(status, request.POST.get("note", "").strip())
        notifications.organisation_status_changed(organisation, request)
        messages.success(request, f"{organisation.name} is now {organisation.get_status_display().lower()}.")
    return redirect_back(request, "portal:organisation_detail", pk=pk)


# ---------------------------------------------------------------------------
# Inbox
# ---------------------------------------------------------------------------
@staff_required
def inbox(request):
    tab = request.GET.get("tab", "messages")
    if tab == "inquiries":
        items = CorporateInquiry.objects.all()
    else:
        tab = "messages"
        items = ContactMessage.objects.all()
    return render(request, "portal/inbox.html", {
        "section": "inbox", "tab": tab, "page": _paginate(request, items, 20),
        "unread": ContactMessage.objects.filter(is_read=False).count(),
        "new_inquiries": CorporateInquiry.objects.filter(status=CorporateInquiry.Status.NEW).count(),
        "inquiry_statuses": CorporateInquiry.Status.choices,
    })


@staff_required
def message_detail(request, pk):
    message = get_object_or_404(ContactMessage, pk=pk)
    if not message.is_read:
        message.is_read = True
        message.save(update_fields=["is_read"])
    return render(request, "portal/message_detail.html", {"section": "inbox", "message": message})


@require_POST
@staff_required
def message_action(request, pk):
    message = get_object_or_404(ContactMessage, pk=pk)
    if request.POST.get("action") == "delete":
        message.delete()
        messages.success(request, "Message deleted.")
        return redirect("portal:inbox")
    message.is_read = not message.is_read
    message.save(update_fields=["is_read"])
    return redirect("portal:inbox")


@require_POST
@staff_required
def inquiry_status(request, pk):
    inquiry = get_object_or_404(CorporateInquiry, pk=pk)
    status = request.POST.get("status")
    if status in CorporateInquiry.Status.values:
        inquiry.status = status
        inquiry.save(update_fields=["status"])
        messages.success(request, f"Inquiry from {inquiry.organisation} marked {inquiry.get_status_display().lower()}.")
    return redirect_back(request, "/manage/inbox/?tab=inquiries")


# ---------------------------------------------------------------------------
# M-PESA transactions (Daraja C2B)
# ---------------------------------------------------------------------------
@staff_required
def mpesa_list(request):
    qs = MpesaTransaction.objects.select_related(
        "enrollment__student__student_profile", "enrollment__service", "applied_by"
    )
    status = request.GET.get("status", "")
    q = request.GET.get("q", "").strip()
    if status:
        qs = qs.filter(status=status)
    if q:
        qs = qs.filter(Q(trans_id__icontains=q) | Q(bill_ref_number__icontains=q) | Q(payer_name__icontains=q)
                       | Q(enrollment__student__full_name__icontains=q))
    totals = MpesaTransaction.objects.filter(status__in=MpesaTransaction.APPLIED).aggregate(t=Sum("amount"))
    cfg = get_config()
    return render(request, "portal/mpesa_list.html", {
        "section": "mpesa", "page": _paginate(request, qs), "status": status, "q": q,
        "statuses": MpesaTransaction.Status.choices, "applied_total": totals["t"] or 0,
        "unmatched": MpesaTransaction.objects.filter(status__in=MpesaTransaction.NEEDS_REVIEW).count(),
        "mpesa": cfg, "mpesa_config": MpesaConfig.load(),
    })


@require_POST
@staff_required
def mpesa_action(request, pk):
    tx = get_object_or_404(MpesaTransaction, pk=pk)
    action = request.POST.get("action")
    if tx.is_applied:
        messages.info(request, f"{tx.trans_id} is already applied to an enrolment.")
    elif action == "assign":
        account = request.POST.get("account", "").strip()
        with transaction.atomic():
            enrollment = mpesa.find_enrollment(account, tx.amount)
            if enrollment is None:
                messages.error(request, f"No unpaid enrolment found for '{account}'. Use a Student ID such as AFA-2026-0001.")
            else:
                mpesa.apply_transaction(tx, enrollment, by=request.user, request=request)
                messages.success(request, f"{tx.trans_id} applied to {enrollment.student.full_name} · {enrollment.service.code}.")
    elif action == "retry":
        mpesa.process_confirmation(tx, request)
        tx.refresh_from_db()
        if tx.is_applied:
            messages.success(request, f"{tx.trans_id} matched and applied.")
        else:
            messages.warning(request, f"Still no match for account '{tx.bill_ref_number}'.")
    elif action == "ignore":
        tx.status = MpesaTransaction.Status.IGNORED
        tx.note = request.POST.get("note", "").strip() or f"Ignored by {request.user.get_short_name()}"
        tx.save(update_fields=["status", "note"])
        messages.success(request, f"{tx.trans_id} marked as ignored.")
    elif action == "reopen":
        tx.status = MpesaTransaction.Status.UNMATCHED
        tx.save(update_fields=["status"])
        messages.success(request, f"{tx.trans_id} reopened for review.")
    else:
        messages.error(request, "Unknown action.")
    return redirect_back(request, "portal:mpesa")


def _site_root(request):
    return f"{request.scheme}://{request.get_host()}"


def _masked(url, token):
    return url.replace(token, token[:4] + "…" + token[-4:]) if token and len(token) > 8 else url


@superuser_required
def mpesa_settings(request):
    config = MpesaConfig.load()
    config = MpesaConfig.objects.get(pk=config.pk)  # fresh row, not the cached copy
    form = MpesaConfigForm(request.POST or None, instance=config, request=request)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.updated_by = request.user
        obj.save()
        cache.delete(daraja.token_cache_key())  # credentials may have changed
        messages.success(request, "M-PESA settings saved.")
        return redirect("portal:mpesa_settings")

    cfg = get_config()
    base = cfg["CALLBACK_BASE_URL"] or _site_root(request)
    try:
        confirmation_url, validation_url = daraja.callback_urls(base)
        url_problem = ""
        try:
            daraja.check_callback_url(confirmation_url)
        except daraja.DarajaError as exc:
            url_problem = str(exc).split("\n")[0]
    except daraja.DarajaError as exc:
        confirmation_url = validation_url = ""
        url_problem = str(exc)
    token = cfg["CALLBACK_TOKEN"]
    registered_ok = (
        config.registered_at and config.registered_confirmation_url == confirmation_url
        and config.registered_validation_url == validation_url
    )
    return render(request, "portal/mpesa_settings.html", {
        "section": "mpesa", "form": form, "config": config, "cfg": cfg,
        "confirmation_url": _masked(confirmation_url, token), "validation_url": _masked(validation_url, token),
        "url_problem": url_problem, "using_request_host": not cfg["CALLBACK_BASE_URL"],
        "registered_ok": registered_ok, "token_locked": "CALLBACK_TOKEN" in cfg["LOCKED"],
        "simulate_form": SimulateForm(), "missing_labels": [k.replace("_", " ").lower() for k in cfg["MISSING"]],
    })


@require_POST
@superuser_required
def mpesa_settings_action(request):
    action = request.POST.get("action")
    config = MpesaConfig.objects.get(pk=MpesaConfig.load().pk)
    cfg = get_config()

    if action == "test":
        try:
            daraja.get_access_token(force_refresh=True)
        except daraja.DarajaError as exc:
            config.record_check(False, exc)
            messages.error(request, f"Connection failed: {exc}")
        else:
            config.record_check(True, f"Connected to the Daraja {cfg['ENVIRONMENT']} API.")
            messages.success(request, f"Connected to Daraja ({cfg['ENVIRONMENT']}). Your credentials work.")

    elif action == "register":
        try:
            confirmation_url, validation_url = daraja.callback_urls(cfg["CALLBACK_BASE_URL"] or _site_root(request))
            result = daraja.register_c2b_urls(confirmation_url, validation_url)
        except daraja.DarajaError as exc:
            messages.error(request, f"Registration failed: {exc}")
        else:
            config.record_registration(confirmation_url, validation_url, result)
            messages.success(request, f"URLs registered with Safaricom for Paybill {cfg['SHORTCODE']}: "
                                      f"{result.get('ResponseDescription', result)}")

    elif action == "simulate":
        form = SimulateForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Enter an account number, amount and test phone number.")
        else:
            try:
                result = daraja.simulate_c2b(form.cleaned_data["amount"], form.cleaned_data["phone"],
                                             form.cleaned_data["account"])
            except daraja.DarajaError as exc:
                messages.error(request, f"Simulation failed: {exc}")
            else:
                messages.success(request, "Sandbox payment sent. It appears under M-PESA payments within a few "
                                          f"seconds if your URLs are registered. ({result.get('ResponseDescription', result)})")

    elif action == "regenerate_token":
        if "CALLBACK_TOKEN" in cfg["LOCKED"]:
            messages.error(request, "The callback token is set on the server (MPESA_CALLBACK_TOKEN).")
        else:
            from payments.models import new_callback_token

            config.callback_token = new_callback_token()
            config.updated_by = request.user
            config.save(update_fields=["callback_token", "updated_by", "updated_at"])
            messages.warning(request, "New callback token created. The old URLs stop working now: click "
                                      "“Register URLs with Safaricom” to send the new ones.")
    else:
        messages.error(request, "Unknown action.")
    return redirect("portal:mpesa_settings")


# ---------------------------------------------------------------------------
# Site settings
# ---------------------------------------------------------------------------
@staff_required
def site_settings(request):
    instance = SiteSettings.load()
    form = SiteSettingsForm(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Site settings saved.")
        return redirect("portal:settings")
    return render(request, "portal/settings.html", {"section": "settings", "form": form})


# Superuser only: this page holds the email password.
@superuser_required
def email_settings(request):
    config = NotificationConfig.load()
    form = NotificationConfigForm(request.POST or None, instance=config)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Email settings saved.")
        return redirect("portal:email_settings")
    return render(request, "portal/email_settings.html", {"section": "email", "form": form})


@require_POST
@superuser_required
def email_test(request):
    host = NotificationConfig.load().smtp_host
    try:
        send_mail("Test email", "Your email settings work.", settings.DEFAULT_FROM_EMAIL, [request.user.email])
    except Exception as exc:
        messages.error(request, f"Test failed: {exc}")
    else:
        if host:
            messages.success(request, f"Test email sent to {request.user.email} through {host}.")
        else:
            messages.warning(request, "No SMTP server is saved here, so the server's default email settings were used.")
    return redirect("portal:email_settings")
