"""Plain-text email notifications sent at key points of the learner journey.

Failures are logged rather than raised so that an email outage never blocks
an admin from approving a student.
"""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse

from .models import SiteSettings

logger = logging.getLogger(__name__)


def _absolute(request, path):
    return request.build_absolute_uri(path) if request else path


def _send(subject, body, to):
    site = SiteSettings.load()
    try:
        send_mail(f"{site.site_name} · {subject}", body, settings.DEFAULT_FROM_EMAIL, [to], fail_silently=False)
    except Exception:  # pragma: no cover - depends on mail server
        logger.exception("Could not send '%s' email to %s", subject, to)


def student_registered(profile, request=None):
    user = profile.user
    _send(
        "Registration received",
        f"Hello {user.get_short_name()},\n\n"
        f"Thank you for registering. Your Student ID is {profile.student_id}.\n"
        "Our admissions team will review your account shortly and email you once it is approved.\n\n"
        f"Sign in any time: {_absolute(request, reverse('accounts:login'))}\n",
        user.email,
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
    _send(subject, body, user.email)


def enrollment_status_changed(enrollment, request=None):
    user = enrollment.student
    _send(
        f"{enrollment.service.code} enrolment update",
        f"Hello {user.get_short_name()},\n\n"
        f"Your enrolment in {enrollment.service.title} is now: {enrollment.get_status_display()}.\n"
        + (f"\nNote: {enrollment.admin_note}\n" if enrollment.admin_note else "")
        + f"\n{_absolute(request, enrollment.get_absolute_url())}\n",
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
    _send(
        "Organisation account update",
        f"Hello {organisation.coordinator.get_short_name()},\n\n"
        f"{organisation.name} is now: {organisation.get_status_display()}.\n"
        + (f"\nNote: {organisation.review_note}\n" if organisation.review_note else "")
        + f"\n{_absolute(request, reverse('organisations:dashboard'))}\n",
        organisation.coordinator.email,
    )


def notify_admins(subject, body):
    """Send a short alert to the configured site contact email."""
    _send(subject, body, SiteSettings.load().contact_email)
