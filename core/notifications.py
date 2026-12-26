"""Plain-text email notifications sent at key points of the learner journey.

Failures are logged rather than raised so that an email outage never blocks
an admin from approving a student.
"""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse

from .models import NotificationConfig, SiteSettings

logger = logging.getLogger(__name__)


def _absolute(request, path):
    return request.build_absolute_uri(path) if request else path


def _send(subject, body, to):
    site = SiteSettings.load()
    try:
        send_mail(f"{site.site_name} · {subject}", body, settings.DEFAULT_FROM_EMAIL, [to], fail_silently=False)
    except Exception:  # pragma: no cover - depends on mail server
        logger.exception("Could not send '%s' email to %s", subject, to)


def admin_recipients():
    saved = NotificationConfig.load().admin_emails.replace(",", "\n").splitlines()
    return [a.strip() for a in saved if a.strip()] or [SiteSettings.load().contact_email]


def _event(event, subject, admin_body, student=None):
    """Email the student and/or the admins, as switched on for this event.

    ``event`` is "registered", "accepted" or "rejected"; ``student`` is (body, address).
    """
    config = NotificationConfig.load()
    if student and getattr(config, f"{event}_student"):
        _send(subject, student[0], student[1])
    if getattr(config, f"{event}_admin"):
        for address in admin_recipients():
            _send(f"Admin: {subject}", admin_body, address)


def student_registered(profile, request=None):
    user = profile.user
    next_step = (
        "" if profile.is_approved
        else "Our admissions team will review your account shortly and email you once it is approved.\n"
    )
    _event(
        "registered", "Registration received",
        f"{user.full_name} ({user.email}) registered as {profile.student_id}.\n"
        f"Review: {_absolute(request, reverse('portal:student_detail', args=[profile.pk]))}\n",
        (
            f"Hello {user.get_short_name()},\n\n"
            f"Thank you for registering. Your Student ID is {profile.student_id}.\n{next_step}\n"
            f"Sign in any time: {_absolute(request, reverse('accounts:login'))}\n",
            user.email,
        ),
    )
    if profile.is_approved:  # auto-approval is on
        student_status_changed(profile, request)


def employee_added(user, organisation):
    """Admin copy only: the employee already receives an invitation email."""
    _event("registered", "Employee registered", f"{user.full_name} ({user.email}) was added by {organisation.name}.\n")


def enrollment_requested(enrollment, request=None):
    user = enrollment.student
    course = f"{enrollment.service.code} · {enrollment.service.title}"
    _event(
        "registered", "Enrolment request received",
        f"{user.full_name} ({user.email}) requested {course} ({enrollment.get_mode_display()}).\n",
        (
            f"Hello {user.get_short_name()},\n\nWe received your enrolment request for {course}.\n"
            f"{_absolute(request, enrollment.get_absolute_url())}\n",
            user.email,
        ),
    )
    if enrollment.status == enrollment.Status.ACTIVE:  # auto-approved
        enrollment_status_changed(enrollment, request)


def organisation_registered(organisation, request=None):
    coordinator = organisation.coordinator
    _event(
        "registered", "Organisation registration received",
        f"{organisation.name} ({organisation.get_industry_display()}) registered. "
        f"Coordinator: {coordinator.full_name} <{coordinator.email}>.\n",
        (
            f"Hello {coordinator.get_short_name()},\n\nWe received the registration for {organisation.name}. "
            "We'll email you once it has been reviewed.\n",
            coordinator.email,
        ),
    )


def student_status_changed(profile, request=None):
    user = profile.user
    if profile.status == profile.Status.APPROVED:
        body = (
            f"Hello {user.get_short_name()},\n\n"
            f"Good news: your account ({profile.student_id}) has been approved.\n"
            "You can now sign in, enrol in programmes and start learning.\n\n"
            f"{_absolute(request, reverse('learning:dashboard'))}\n"
        )
        subject = "Your account is approved"
    else:
        body = (
            f"Hello {user.get_short_name()},\n\n"
            f"Your account status is now: {profile.get_status_display()}.\n"
            + (f"\nNote from admissions: {profile.review_note}\n" if profile.review_note else "")
            + "\nReply to this email if you have any questions.\n"
        )
        subject = "Account status update"

    event = {profile.Status.APPROVED: "accepted", profile.Status.REJECTED: "rejected"}.get(profile.status)
    if not event:  # e.g. suspended: always tell the student
        _send(subject, body, user.email)
        return
    _event(
        event, subject,
        f"{user.full_name} ({user.email}, {profile.student_id}) is now: {profile.get_status_display()}.\n"
        + (f"\nNote: {profile.review_note}\n" if profile.review_note else ""),
        (body, user.email),
    )


def enrollment_status_changed(enrollment, request=None):
    user = enrollment.student
    subject = f"{enrollment.service.code} enrolment update"
    body = (
        f"Hello {user.get_short_name()},\n\n"
        f"Your enrolment in {enrollment.service.title} is now: {enrollment.get_status_display()}.\n"
        + (f"\nNote: {enrollment.admin_note}\n" if enrollment.admin_note else "")
        + f"\n{_absolute(request, enrollment.get_absolute_url())}\n"
    )
    event = {enrollment.Status.ACTIVE: "accepted", enrollment.Status.REJECTED: "rejected"}.get(enrollment.status)
    if not event:  # e.g. cancelled
        _send(subject, body, user.email)
        return
    _event(
        event, subject,
        f"{user.full_name} ({user.email}): enrolment in {enrollment.service.title} is now "
        f"{enrollment.get_status_display()}.\n",
        (body, user.email),
    )


def payment_rejected(enrollment, request=None):
    user = enrollment.student
    _send(
        f"{enrollment.service.code} payment not received",
        f"Hello {user.get_short_name()},\n\n{enrollment.admin_note}\n\n"
        f"{_absolute(request, enrollment.get_absolute_url())}\n",
        user.email,
    )


def payment_confirmed(enrollment, request=None):
    user = enrollment.student
    _send(
        "Payment confirmed",
        f"Hello {user.get_short_name()},\n\n"
        f"We have confirmed your payment for {enrollment.service.title}"
        + (f" (ref {enrollment.payment_reference})" if enrollment.payment_reference else "")
        + ".\nThank you!\n",
        user.email,
    )


def payment_partial(enrollment, mpesa_tx, request=None):
    user = enrollment.student
    _send(
        "Part payment received",
        f"Hello {user.get_short_name()},\n\n"
        f"We received KES {mpesa_tx.amount:,.2f} (M-PESA {mpesa_tx.trans_id}) for {enrollment.service.title}.\n"
        f"Paid so far: KES {enrollment.amount_paid:,.2f} of KES {enrollment.amount_due:,.2f}. "
        f"Balance: KES {enrollment.balance_due:,.2f}.\n\n"
        f"Pay the balance to the same Paybill using your Student ID as the account number.\n"
        f"{_absolute(request, enrollment.get_absolute_url())}\n",
        user.email,
    )


def certificate_issued(certificate, request=None):
    user = certificate.student
    _send(
        "Your certificate is ready",
        f"Congratulations {user.get_short_name()}!\n\n"
        f"Certificate {certificate.certificate_id} for {certificate.service.title} has been issued.\n"
        f"View and print it here: {_absolute(request, certificate.get_absolute_url())}\n",
        user.email,
    )


def organisation_status_changed(organisation, request=None):
    coordinator = organisation.coordinator
    subject = "Organisation account update"
    body = (
        f"Hello {coordinator.get_short_name()},\n\n"
        f"{organisation.name} is now: {organisation.get_status_display()}.\n"
        + (f"\nNote: {organisation.review_note}\n" if organisation.review_note else "")
        + f"\n{_absolute(request, reverse('organisations:dashboard'))}\n"
    )
    event = {organisation.Status.APPROVED: "accepted", organisation.Status.REJECTED: "rejected"}.get(organisation.status)
    if not event:
        _send(subject, body, coordinator.email)
        return
    _event(
        event, subject, f"{organisation.name} is now: {organisation.get_status_display()}.\n",
        (body, coordinator.email),
    )


def notify_admins(subject, body):
    """Send a short alert to the admin recipients."""
    for address in admin_recipients():
        _send(subject, body, address)
