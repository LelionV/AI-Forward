import csv

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.forms import PasswordResetForm
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.crypto import get_random_string
from django.views.decorators.http import require_POST

from accounts.decorators import org_admin_required
from accounts.models import StudentProfile, User
from core import notifications
from learning.models import Enrollment

from .forms import AddEmployeeForm, EnrolEmployeeForm, OrganisationRegistrationForm
from .models import EmployeeProfile


def portal(request):
    """Public Employee Training Portal page with organisation registration."""
    if request.user.is_authenticated and hasattr(request.user, "coordinated_organisation"):
        return redirect("organisations:dashboard")
    form = OrganisationRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        organisation = form.save()
        login(request, organisation.coordinator, backend="django.contrib.auth.backends.ModelBackend")
        notifications.notify_admins(
            "New organisation registration",
            f"{organisation.name} ({organisation.get_industry_display()}) registered. "
            f"Coordinator: {organisation.coordinator.full_name} <{organisation.coordinator.email}>.",
        )
        messages.success(request, f"{organisation.name} is registered. We'll notify you once it's approved.")
        return redirect("organisations:dashboard")
    return render(request, "organisations/portal.html", {"form": form})


def _enrol(employee_user, service, organisation):
    enrollment, created = Enrollment.objects.get_or_create(
        student=employee_user, service=service,
        defaults={"mode": Enrollment.Mode.CORPORATE, "organisation": organisation, "amount_due": service.fee},
    )
    if created and service.auto_approve_enrolment:
        enrollment.approve()
    return enrollment, created


@org_admin_required
def dashboard(request):
    organisation = request.user.coordinated_organisation
    employees = organisation.employees.select_related("user", "user__student_profile").prefetch_related(
        "user__enrollments__service__units", "user__enrollments__progress", "user__enrollments__certificate"
    )
    add_form = AddEmployeeForm(prefix="add")
    enrol_form = EnrolEmployeeForm(organisation, prefix="enrol")

    enrollments = Enrollment.objects.filter(organisation=organisation)
    stats = {
        "employees": employees.filter(user__is_active=True).count(),
        "enrolments": enrollments.exclude(status__in=["rejected", "cancelled"]).count(),
        "completed": enrollments.filter(status="completed").count(),
        "certificates": enrollments.filter(certificate__isnull=False, certificate__is_revoked=False).count(),
    }
    return render(request, "organisations/dashboard.html", {
        "organisation": organisation, "employees": employees, "add_form": add_form,
        "enrol_form": enrol_form, "stats": stats,
    })


@require_POST
@org_admin_required
def add_employee(request):
    organisation = request.user.coordinated_organisation
    if not organisation.is_approved:
        messages.error(request, "Your organisation must be approved before adding employees.")
        return redirect("organisations:dashboard")
    form = AddEmployeeForm(request.POST, prefix="add")
    if not form.is_valid():
        for field, errors in form.errors.items():
            messages.error(request, f"{form.fields[field].label or field}: {errors.as_text().lstrip('* ')}" if field in form.fields else errors.as_text())
        return redirect("organisations:dashboard")

    data = form.cleaned_data
    with transaction.atomic():
        # A random password nobody knows; the employee replaces it via the emailed link.
        # (Django's reset form skips accounts with no usable password.)
        user = User.objects.create_user(
            email=data["email"], password=get_random_string(40), full_name=data["full_name"].strip(),
            phone=data["phone"].strip(), role=User.Role.EMPLOYEE,
        )
        StudentProfile.objects.create(
            user=user, country=organisation.country, background=StudentProfile.Background.PROFESSIONAL,
            status=StudentProfile.Status.APPROVED, reviewed_at=timezone.now(),
            review_note=f"Added by {organisation.name}",
        )
        EmployeeProfile.objects.create(
            user=user, organisation=organisation, department=data["department"], job_title=data["job_title"],
        )
        if data.get("service"):
            _enrol(user, data["service"], organisation)

    # Email a secure link so the employee sets their own password.
    reset = PasswordResetForm({"email": user.email})
    if reset.is_valid():
        reset.save(
            request=request, use_https=request.is_secure(),
            subject_template_name="registration/employee_invite_subject.txt",
            email_template_name="registration/employee_invite_email.txt",
            extra_email_context={"organisation": organisation},
        )
    messages.success(request, f"{user.full_name} was added and has been emailed a link to set their password.")
    return redirect("organisations:dashboard")


@require_POST
@org_admin_required
def enrol_employee(request):
    organisation = request.user.coordinated_organisation
    if not organisation.is_approved:
        messages.error(request, "Your organisation must be approved first.")
        return redirect("organisations:dashboard")
    form = EnrolEmployeeForm(organisation, request.POST, prefix="enrol")
    if form.is_valid():
        employee = form.cleaned_data["employee"]
        service = form.cleaned_data["service"]
        _, created = _enrol(employee.user, service, organisation)
        if created:
            messages.success(request, f"{employee.user.full_name} enrolled in {service.title}.")
        else:
            messages.info(request, f"{employee.user.full_name} is already enrolled in {service.title}.")
    else:
        messages.error(request, "Choose an employee and a programme.")
    return redirect("organisations:dashboard")


@require_POST
@org_admin_required
def toggle_employee(request, pk):
    organisation = request.user.coordinated_organisation
    employee = get_object_or_404(EmployeeProfile, pk=pk, organisation=organisation)
    employee.user.is_active = not employee.user.is_active
    employee.user.save(update_fields=["is_active"])
    state = "reactivated" if employee.user.is_active else "deactivated"
    messages.success(request, f"{employee.user.full_name}'s account was {state}.")
    return redirect("organisations:dashboard")


@org_admin_required
def export_report(request):
    organisation = request.user.coordinated_organisation
    response = HttpResponse(content_type="text/csv")
    filename = f"{organisation.name.replace(' ', '_')}_training_report_{timezone.localdate():%Y%m%d}.csv"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow([
        "Employee", "Email", "Department", "Job title", "Student ID", "Programme", "Status",
        "Progress %", "Payment", "Certificate ID", "Enrolled on", "Completed on",
    ])
    rows = Enrollment.objects.filter(organisation=organisation).select_related(
        "student__employee_profile", "student__student_profile", "service"
    ).prefetch_related("progress", "service__units")
    for e in rows:
        emp = getattr(e.student, "employee_profile", None)
        cert = getattr(e, "certificate", None)
        writer.writerow([
            e.student.full_name, e.student.email, emp.department if emp else "", emp.job_title if emp else "",
            e.student.student_profile.student_id if hasattr(e.student, "student_profile") else "",
            e.service.title, e.get_status_display(), e.progress_percent, e.get_payment_status_display(),
            cert.certificate_id if cert and not cert.is_revoked else "",
            timezone.localtime(e.created_at).date(), timezone.localtime(e.completed_at).date() if e.completed_at else "",
        ])
    return response
