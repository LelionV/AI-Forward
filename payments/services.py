"""Turn Safaricom C2B callbacks into confirmed enrolment payments.

The account number customers type on the Paybill is their Student ID, e.g.
AFA-2026-0001. Dashes, spaces and letter case are ignored (AFA20260001 works).
A learner with several unpaid programmes can target one by adding its code:
AFA-2026-0001-LVL2. Part payments accumulate until the fee is covered.
"""
import logging
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from accounts.models import StudentProfile
from core import notifications
from learning.models import Enrollment

from .models import MpesaTransaction

logger = logging.getLogger(__name__)

REF_PATTERN = re.compile(r"^(?P<prefix>[A-Z]+)(?P<year>\d{4})(?P<num>\d{4,6})(?P<code>[A-Z0-9]*)$")
OPEN_STATUSES = [Enrollment.Status.PENDING, Enrollment.Status.ACTIVE, Enrollment.Status.COMPLETED]
UNPAID_STATUSES = [Enrollment.PaymentStatus.UNPAID, Enrollment.PaymentStatus.SUBMITTED, Enrollment.PaymentStatus.PARTIAL]


def _alnum(value):
    return re.sub(r"[^A-Z0-9]", "", (value or "").upper())


def parse_account(bill_ref):
    """'afa-2026-0001 lvl2' -> ('AFA-2026-0001', 'LVL2'); returns (None, None) if it isn't a Student ID."""
    match = REF_PATTERN.match(_alnum(bill_ref))
    if not match or match["prefix"] != _alnum(settings.STUDENT_ID_PREFIX):
        return None, None
    student_id = f"{settings.STUDENT_ID_PREFIX}-{match['year']}-{match['num']}"
    return student_id, match["code"] or None


def find_enrollment(bill_ref, amount=None):
    """The enrolment this payment is for, or None. Must be called inside a transaction."""
    student_id, code = parse_account(bill_ref)
    if not student_id:
        return None
    profile = StudentProfile.objects.select_related("user").filter(student_id__iexact=student_id).first()
    if profile is None:
        return None
    candidates = list(
        Enrollment.objects.select_for_update()
        .filter(student=profile.user, status__in=OPEN_STATUSES, payment_status__in=UNPAID_STATUSES)
        .select_related("service").order_by("created_at")
    )
    if code:
        candidates = [e for e in candidates if _alnum(e.service.code) == code] or candidates
    if not candidates:
        return None
    if amount is not None:
        for e in candidates:
            if e.balance_due == amount:
                return e
    return candidates[0]


def account_is_payable(bill_ref):
    """Used by the validation URL: is there an unpaid enrolment behind this account number?"""
    student_id, _ = parse_account(bill_ref)
    if not student_id:
        return False
    return Enrollment.objects.filter(
        student__student_profile__student_id__iexact=student_id,
        status__in=OPEN_STATUSES, payment_status__in=UNPAID_STATUSES,
    ).exists()


def _parse_amount(value):
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError):
        return None


def _parse_time(value):
    try:
        naive = datetime.strptime(str(value), "%Y%m%d%H%M%S")
    except (TypeError, ValueError):
        return None
    return timezone.make_aware(naive, timezone.get_fixed_timezone(180))  # M-PESA reports EAT (UTC+3)


def record_confirmation(payload):
    """Store a confirmation callback. Returns (transaction, created). Safe to call twice for the same TransID."""
    trans_id = str(payload.get("TransID", "")).strip().upper()
    amount = _parse_amount(payload.get("TransAmount"))
    if not trans_id or amount is None:
        raise ValueError("Callback is missing TransID or TransAmount.")
    names = " ".join(n for n in (str(payload.get(k) or "").strip() for k in ("FirstName", "MiddleName", "LastName")) if n)
    return MpesaTransaction.objects.get_or_create(trans_id=trans_id, defaults={
        "transaction_type": str(payload.get("TransactionType", ""))[:40],
        "trans_time": _parse_time(payload.get("TransTime")),
        "amount": amount,
        "business_short_code": str(payload.get("BusinessShortCode", ""))[:20],
        "bill_ref_number": str(payload.get("BillRefNumber", "")).strip()[:64],
        "invoice_number": str(payload.get("InvoiceNumber", ""))[:64],
        "org_account_balance": str(payload.get("OrgAccountBalance", ""))[:40],
        "third_party_trans_id": str(payload.get("ThirdPartyTransID", ""))[:64],
        "msisdn": str(payload.get("MSISDN", ""))[:128],
        "payer_name": names[:150],
        "raw_payload": payload,
    })


@transaction.atomic
def apply_transaction(tx, enrollment, by=None, request=None):
    """Credit a transaction to an enrolment and confirm it once the fee is covered."""
    tx = MpesaTransaction.objects.select_for_update().get(pk=tx.pk)
    if tx.is_applied:
        raise ValueError(f"{tx.trans_id} has already been applied.")
    enrollment = Enrollment.objects.select_for_update().select_related("student", "service").get(pk=enrollment.pk)

    enrollment.amount_paid = (enrollment.amount_paid or Decimal("0")) + tx.amount
    enrollment.payment_reference = tx.trans_id
    enrollment.payment_phone = tx.msisdn[:30]
    enrollment.payment_submitted_at = enrollment.payment_submitted_at or timezone.now()
    fully_paid = enrollment.amount_paid >= enrollment.amount_due
    if fully_paid:
        enrollment.payment_status = Enrollment.PaymentStatus.CONFIRMED
        enrollment.payment_confirmed_at = timezone.now()
        enrollment.payment_confirmed_by = by
        tx.status = MpesaTransaction.Status.OVERPAID if enrollment.amount_paid > enrollment.amount_due else MpesaTransaction.Status.MATCHED
    else:
        enrollment.payment_status = Enrollment.PaymentStatus.PARTIAL
        tx.status = MpesaTransaction.Status.PARTIAL
    enrollment.save(update_fields=[
        "amount_paid", "payment_reference", "payment_phone", "payment_submitted_at",
        "payment_status", "payment_confirmed_at", "payment_confirmed_by",
    ])

    tx.enrollment = enrollment
    tx.applied_at = timezone.now()
    tx.applied_by = by
    if tx.status == MpesaTransaction.Status.OVERPAID:
        tx.note = f"Overpaid by KES {enrollment.amount_paid - enrollment.amount_due:,.2f}. Refund or credit manually."
    tx.save(update_fields=["status", "enrollment", "applied_at", "applied_by", "note"])

    transaction.on_commit(lambda: _notify_applied(tx, enrollment, request))
    return tx


def _notify_applied(tx, enrollment, request):
    if enrollment.payment_status == Enrollment.PaymentStatus.CONFIRMED:
        notifications.payment_confirmed(enrollment, request)
    else:
        notifications.payment_partial(enrollment, tx, request)
    if tx.status == MpesaTransaction.Status.OVERPAID:
        notifications.notify_admins(
            "M-PESA overpayment",
            f"{tx.trans_id}: {enrollment.student.full_name} paid KES {tx.amount} for {enrollment.service.code}. {tx.note}",
        )


def process_confirmation(tx, request=None):
    """Auto-match a freshly recorded transaction. Leaves it 'unmatched' for an admin if no enrolment fits."""
    with transaction.atomic():
        enrollment = find_enrollment(tx.bill_ref_number, tx.amount)
        if enrollment is not None:
            return apply_transaction(tx, enrollment, request=request)
        tx.status = MpesaTransaction.Status.UNMATCHED
        tx.note = "No unpaid enrolment matches this account number."
        tx.save(update_fields=["status", "note"])
    notifications.notify_admins(
        "M-PESA payment needs review",
        f"{tx.trans_id}: KES {tx.amount} from {tx.payer_name or 'unknown payer'} with account "
        f"'{tx.bill_ref_number}' could not be matched to an enrolment. Assign it in the management portal.",
    )
    return tx
