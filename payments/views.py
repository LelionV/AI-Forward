"""Endpoints Safaricom calls for C2B payments.

Both URLs contain the secret callback token from M-PESA settings, and requests
can also be limited to Safaricom's IP addresses. Daraja does not sign callbacks.
When automatic confirmation is switched off, payments are still recorded but
left for an administrator to apply.
"""
import json
import logging

from django.http import HttpResponseForbidden, JsonResponse
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import services
from .conf import get_config

logger = logging.getLogger(__name__)

ACCEPT = {"ResultCode": "0", "ResultDesc": "Accepted"}
REJECT_ACCOUNT = {"ResultCode": "C2B00012", "ResultDesc": "Rejected"}  # Invalid account number
REJECT_OTHER = {"ResultCode": "C2B00016", "ResultDesc": "Rejected"}


def _client_ip(request, cfg):
    if cfg["TRUST_X_FORWARDED_FOR"]:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


def _authorised(request, token, cfg):
    expected = cfg["CALLBACK_TOKEN"]
    if not expected or not constant_time_compare(token, expected):
        return False
    allowed = cfg["ALLOWED_IPS"]
    if allowed and _client_ip(request, cfg) not in allowed:
        logger.warning("Rejected M-PESA callback from unlisted IP %s", _client_ip(request, cfg))
        return False
    return True


def _payload(request):
    try:
        data = json.loads(request.body.decode() or "{}")
    except (UnicodeDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


@csrf_exempt
@require_POST
def c2b_validation(request, token):
    """Called before M-PESA completes the payment (only if Safaricom enabled external validation)."""
    cfg = get_config()
    if not _authorised(request, token, cfg):
        return HttpResponseForbidden()
    payload = _payload(request)
    if payload is None:
        return JsonResponse(REJECT_OTHER)
    if cfg["ENABLED"] and cfg["VALIDATE_ACCOUNT"] and not services.account_is_payable(payload.get("BillRefNumber")):
        logger.info("Rejected C2B payment for unknown account %r", payload.get("BillRefNumber"))
        return JsonResponse(REJECT_ACCOUNT)
    return JsonResponse(ACCEPT)


@csrf_exempt
@require_POST
def c2b_confirmation(request, token):
    """Called after a successful payment. Always acknowledged so Safaricom stops retrying."""
    cfg = get_config()
    if not _authorised(request, token, cfg):
        return HttpResponseForbidden()
    payload = _payload(request)
    if payload is None:
        return JsonResponse({"ResultCode": "1", "ResultDesc": "Invalid JSON"}, status=400)
    try:
        tx, created = services.record_confirmation(payload)
    except ValueError as exc:
        logger.error("Bad C2B confirmation: %s · %s", exc, payload)
        return JsonResponse({"ResultCode": "1", "ResultDesc": str(exc)}, status=400)

    if created and not cfg["ENABLED"]:
        # Switched off: keep the record (status "Received") for an admin to apply by hand.
        tx.note = "Automatic confirmation was off when this payment arrived."
        tx.save(update_fields=["note"])
    elif created:
        try:
            services.process_confirmation(tx, request)
        except Exception:  # never fail the acknowledgement; the payment is stored for review
            logger.exception("Could not auto-match M-PESA transaction %s", tx.trans_id)
    return JsonResponse(ACCEPT)
