from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import approved_learner_required
from core import notifications
from core.models import Announcement
from core.utils import redirect_back
from services.models import Service, Unit

from .forms import EnrollForm, PaymentSubmissionForm
from .models import Enrollment, UnitProgress


@login_required
def dashboard(request):
    user = request.user
    profile = getattr(user, "student_profile", None)
    if profile is None:
        if user.is_staff:
            return redirect("portal:overview")
        if hasattr(user, "coordinated_organisation"):
            return redirect("organisations:dashboard")
        messages.info(request, "This account has no learner profile.")
        return redirect("core:home")

    enrollments = (
        user.enrollments.select_related("service", "certificate")
        .prefetch_related("progress", "service__units")
    )

    if not profile.is_approved:
        return render(request, "learning/pending.html", {"profile": profile, "enrollments": enrollments})

    is_employee = hasattr(user, "employee_profile")
    audience = Announcement.Audience.EMPLOYEES if is_employee else Announcement.Audience.STUDENTS
    announcements = Announcement.objects.filter(is_published=True).filter(
        Q(audience=Announcement.Audience.ALL) | Q(audience=audience)
    )[:3]

    enrolled_ids = enrollments.values_list("service_id", flat=True)
    available = Service.objects.on_programmes_page().filter(accepts_enrolment=True).exclude(id__in=enrolled_ids)

    active = [e for e in enrollments if e.status in (Enrollment.Status.ACTIVE, Enrollment.Status.PENDING)]
    stats = {
        "enrolled": sum(1 for e in enrollments if e.status not in (Enrollment.Status.REJECTED, Enrollment.Status.CANCELLED)),
        "completed": sum(1 for e in enrollments if e.status == Enrollment.Status.COMPLETED),
        "certificates": sum(1 for e in enrollments if e.has_certificate and not e.certificate.is_revoked),
        "average": round(sum(e.progress_percent for e in active) / len(active)) if active else 0,
    }
    return render(request, "learning/dashboard.html", {
        "profile": profile, "enrollments": enrollments, "available": available,
        "announcements": announcements, "stats": stats, "is_employee": is_employee,
    })


@approved_learner_required
def enroll(request, slug):
    service = get_object_or_404(Service.objects.active(), slug=slug)
    existing = Enrollment.objects.filter(student=request.user, service=service).first()
    if existing:
        messages.info(request, f"You're already enrolled in {service.title}.")
        return redirect(existing)
    if not service.is_open:
        messages.error(request, "This programme is not taking new enrolments right now.")
        return redirect(service)

    form = EnrollForm(service, request.POST or None)
    if request.method == "POST" and form.is_valid():
        enrollment = Enrollment.objects.create(
            student=request.user, service=service, mode=form.cleaned_data["mode"], amount_due=service.fee,
        )
        if service.auto_approve_enrolment:
            enrollment.approve()
            messages.success(request, f"You're enrolled in {service.title}. Start learning below.")
        else:
            messages.success(request, f"Enrolment request for {service.title} sent. An administrator will review it shortly.")
            notifications.notify_admins(
                "New enrolment request",
                f"{request.user.full_name} requested {service.code} · {service.title} ({enrollment.get_mode_display()}).",
            )
        return redirect(enrollment)
    return render(request, "learning/enroll.html", {"service": service, "form": form})


def _own_enrollment(request, pk):
    return get_object_or_404(
        Enrollment.objects.select_related("service", "student__student_profile"),
        pk=pk, student=request.user,
    )


@login_required
def enrollment_detail(request, pk):
    enrollment = _own_enrollment(request, pk)
    units = enrollment.service.units.all()
    done = enrollment.completed_unit_ids
    payment_form = None
    if not enrollment.is_paid and enrollment.status not in (Enrollment.Status.REJECTED, Enrollment.Status.CANCELLED):
        initial = {"payment_phone": request.user.phone}
        if enrollment.payment_status != Enrollment.PaymentStatus.SUBMITTED:
            initial["payment_reference"] = ""  # a part payment's receipt is already applied; ask for a new one
        payment_form = PaymentSubmissionForm(instance=enrollment, initial=initial)
    return render(request, "learning/enrollment_detail.html", {
        "enrollment": enrollment,
        "units": [(u, u.id in done) for u in units],
        "payment_form": payment_form,
    })


@login_required
def unit_detail(request, pk, unit_pk):
    enrollment = _own_enrollment(request, pk)
    if not enrollment.can_study:
        messages.warning(request, "Study materials unlock once your enrolment is approved.")
        return redirect(enrollment)
    unit = get_object_or_404(Unit, pk=unit_pk, service=enrollment.service)
    units = list(enrollment.service.units.all())
    index = units.index(unit)
    return render(request, "learning/unit_detail.html", {
        "enrollment": enrollment, "unit": unit,
        "is_done": UnitProgress.objects.filter(enrollment=enrollment, unit=unit).exists(),
        "previous": units[index - 1] if index > 0 else None,
        "next": units[index + 1] if index < len(units) - 1 else None,
    })


@require_POST
@login_required
def toggle_unit(request, pk, unit_pk):
    enrollment = _own_enrollment(request, pk)
    if not enrollment.can_study:
        messages.warning(request, "This enrolment isn't active yet.")
        return redirect(enrollment)
    if enrollment.has_certificate:
        messages.info(request, "Progress is locked after a certificate has been issued.")
        return redirect(enrollment)
    unit = get_object_or_404(Unit, pk=unit_pk, service=enrollment.service)
    progress = UnitProgress.objects.filter(enrollment=enrollment, unit=unit).first()
    if progress:
        progress.delete()
        if enrollment.status == Enrollment.Status.COMPLETED:
            enrollment.status = Enrollment.Status.ACTIVE
            enrollment.completed_at = None
            enrollment.save(update_fields=["status", "completed_at"])
    else:
        UnitProgress.objects.create(enrollment=enrollment, unit=unit)
        enrollment.mark_completed_if_done()
        if enrollment.status == Enrollment.Status.COMPLETED:
            messages.success(request, "All units complete! Your certificate will be issued once an instructor verifies your work.")
            notifications.notify_admins(
                "Learner completed all units",
                f"{request.user.full_name} completed {enrollment.service.title} and is awaiting certificate review.",
            )
    return redirect_back(request, enrollment.get_absolute_url())


@require_POST
@login_required
def submit_payment(request, pk):
    enrollment = _own_enrollment(request, pk)
    if enrollment.is_paid:
        messages.info(request, "This enrolment is already paid.")
        return redirect(enrollment)
    form = PaymentSubmissionForm(request.POST, instance=enrollment)
    if form.is_valid():
        # If Safaricom already pushed this receipt but it couldn't be matched (e.g. a wrong
        # account number was typed), apply it straight away instead of waiting for an admin.
        from payments.models import MpesaTransaction
        from payments.services import apply_transaction

        code = form.cleaned_data["payment_reference"]
        waiting = MpesaTransaction.objects.filter(
            trans_id=code, status__in=[MpesaTransaction.Status.UNMATCHED, MpesaTransaction.Status.RECEIVED]
        ).first()
        if waiting:
            apply_transaction(waiting, enrollment, request=request)
            enrollment.refresh_from_db()
            if enrollment.is_paid:
                messages.success(request, f"M-PESA payment {code} found and applied. Your tuition is fully paid.")
            else:
                messages.success(request, f"M-PESA payment {code} applied. Balance: KES {enrollment.balance_due:,.0f}.")
            return redirect(enrollment)
        enrollment = form.save(commit=False)
        enrollment.payment_status = Enrollment.PaymentStatus.SUBMITTED
        enrollment.payment_submitted_at = timezone.now()
        enrollment.save()
        notifications.notify_admins(
            "Payment submitted",
            f"{request.user.full_name} submitted M-PESA code {enrollment.payment_reference} for {enrollment.service.code}.",
        )
        messages.success(request, "Payment details received. We'll confirm them shortly.")
    else:
        for error in form.errors.values():
            messages.error(request, error.as_text().lstrip("* "))
    return redirect(enrollment)


@require_POST
@login_required
def cancel_enrollment(request, pk):
    enrollment = _own_enrollment(request, pk)
    if enrollment.status != Enrollment.Status.PENDING or enrollment.payment_status == Enrollment.PaymentStatus.CONFIRMED:
        messages.error(request, "Only unpaid pending requests can be withdrawn. Contact admissions for help.")
        return redirect(enrollment)
    title = enrollment.service.title
    enrollment.delete()
    messages.success(request, f"Your request for {title} was withdrawn.")
    return redirect("learning:dashboard")
