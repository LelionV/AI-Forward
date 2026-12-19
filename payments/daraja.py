"""Minimal Safaricom Daraja client for C2B (standard library only, no extra dependency).

    from payments import daraja
    daraja.register_c2b_urls()               # one-time per shortcode
    daraja.simulate_c2b(100, "254708374149", "AFA-2026-0001")   # sandbox only
"""
import base64
import hashlib
import json
import logging
import re
import urllib.error
import urllib.request

from django.core.cache import cache
from django.urls import reverse

from .conf import get_config

logger = logging.getLogger(__name__)

BASE_URLS = {
    "sandbox": "https://sandbox.safaricom.co.ke",
    "production": "https://api.safaricom.co.ke",
}
TOKEN_CACHE_PREFIX = "daraja_access_token"

# Daraja refuses to register callback URLs that contain any of these words.
FORBIDDEN_URL_WORDS = ("mpesa", "m-pesa", "safaricom", "exe", "exec", "cmd", "sql", "query")


class DarajaError(Exception):
    """Raised when Daraja returns an error or cannot be reached."""


def config():
    return get_config()


def token_cache_key(cfg=None):
    """Tokens are cached per environment + consumer key, so changing credentials never reuses an old token."""
    cfg = cfg or config()
    digest = hashlib.sha256(f"{cfg['ENVIRONMENT']}:{cfg['CONSUMER_KEY']}".encode()).hexdigest()[:16]
    return f"{TOKEN_CACHE_PREFIX}:{digest}"


def base_url():
    env = config()["ENVIRONMENT"]
    if env not in BASE_URLS:
        raise DarajaError(f"Environment must be 'sandbox' or 'production', not {env!r}.")
    return BASE_URLS[env]


def _request(method, path, payload=None, headers=None):
    cfg = config()
    url = base_url() + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Content-Type": "application/json", "Accept": "application/json", **(headers or {}),
    })
    try:
        with urllib.request.urlopen(req, timeout=cfg["TIMEOUT"] or 30) as resp:
            body = resp.read().decode() or "{}"
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        logger.warning("Daraja %s %s failed: %s %s", method, path, exc.code, detail)
        raise DarajaError(f"Daraja returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise DarajaError(f"Could not reach Daraja: {exc.reason}") from exc
    try:
        return json.loads(body)
    except ValueError as exc:
        raise DarajaError(f"Daraja sent a non-JSON response: {body[:200]}") from exc


def get_access_token(force_refresh=False):
    """OAuth client-credentials token, cached until shortly before it expires."""
    cfg = config()
    if not force_refresh:
        token = cache.get(token_cache_key(cfg))
        if token:
            return token
    key, secret = cfg["CONSUMER_KEY"], cfg["CONSUMER_SECRET"]
    if not key or not secret:
        raise DarajaError("Enter the consumer key and consumer secret in M-PESA settings first.")
    basic = base64.b64encode(f"{key}:{secret}".encode()).decode()
    data = _request("GET", "/oauth/v1/generate?grant_type=client_credentials", headers={"Authorization": f"Basic {basic}"})
    token = data.get("access_token")
    if not token:
        raise DarajaError(f"No access_token in Daraja response: {data}")
    expires = int(data.get("expires_in", 3599))
    cache.set(token_cache_key(cfg), token, max(expires - 60, 60))
    return token


def _authorised(method, path, payload):
    return _request(method, path, payload, headers={"Authorization": f"Bearer {get_access_token()}"})


# ---------------------------------------------------------------------------
# Callback URLs
# ---------------------------------------------------------------------------
def callback_urls(base=None):
    """Absolute confirmation and validation URLs for this site."""
    cfg = config()
    base = (base or cfg["CALLBACK_BASE_URL"]).rstrip("/")
    token = cfg["CALLBACK_TOKEN"]
    if not base:
        raise DarajaError("Enter the public site address (e.g. https://aiforwardafrica.com) in M-PESA settings.")
    if not token:
        raise DarajaError("No callback token yet. Generate one in M-PESA settings.")
    return (
        base + reverse("payments:c2b_confirmation", args=[token]),
        base + reverse("payments:c2b_validation", args=[token]),
    )


def check_callback_url(url, environment=None):
    """Raise DarajaError if Daraja would reject this URL."""
    lowered = url.lower()
    bad = [w for w in FORBIDDEN_URL_WORDS if w in lowered]
    if bad:
        raise DarajaError(
            f"Daraja rejects callback URLs containing {', '.join(repr(b) for b in bad)}: {url}\n"
            "Change the domain/path or generate a new MPESA_CALLBACK_TOKEN."
        )
    if (environment or config()["ENVIRONMENT"]) == "production" and not url.startswith("https://"):
        raise DarajaError("Production callback URLs must use HTTPS.")
    if re.search(r"//(localhost|127\.|0\.0\.0\.0)", lowered):
        raise DarajaError("Safaricom cannot reach localhost. Use your public domain (or a tunnel in sandbox).")


# ---------------------------------------------------------------------------
# C2B API calls
# ---------------------------------------------------------------------------
def register_c2b_urls(confirmation_url=None, validation_url=None, response_type=None, shortcode=None):
    if not (confirmation_url and validation_url):
        confirmation_url, validation_url = callback_urls()
    for url in (confirmation_url, validation_url):
        check_callback_url(url)
    payload = {
        "ShortCode": shortcode or config()["SHORTCODE"],
        "ResponseType": response_type or config()["RESPONSE_TYPE"],
        "ConfirmationURL": confirmation_url,
        "ValidationURL": validation_url,
    }
    if not payload["ShortCode"]:
        raise DarajaError("Enter your Paybill number in M-PESA settings first.")
    if payload["ResponseType"] not in ("Completed", "Cancelled"):
        raise DarajaError("Response type must be 'Completed' or 'Cancelled'.")
    return _authorised("POST", f"/mpesa/c2b/{config()['API_VERSION']}/registerurl", payload)


def simulate_c2b(amount, msisdn, bill_ref, shortcode=None, command_id="CustomerPayBillOnline"):
    """Sandbox only: ask Daraja to send a fake payment to the registered URLs."""
    if config()["ENVIRONMENT"] != "sandbox":
        raise DarajaError("C2B simulation is only available in the sandbox.")
    payload = {
        "ShortCode": shortcode or config()["SHORTCODE"],
        "CommandID": command_id,
        "Amount": int(amount),
        "Msisdn": msisdn,
        "BillRefNumber": bill_ref,
    }
    return _authorised("POST", f"/mpesa/c2b/{config()['API_VERSION']}/simulate", payload)
