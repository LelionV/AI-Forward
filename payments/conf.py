"""Effective M-PESA configuration: values saved in the web interface, with any
MPESA_* environment variables taking precedence.

    from payments.conf import get_config
    cfg = get_config()
    cfg["SHORTCODE"], cfg["ENABLED"], cfg["LOCKED"]
"""
import ipaddress
import re

from django.conf import settings

# config key -> (MpesaConfig field, type)
FIELDS = {
    "ACTIVE": ("is_active", bool),
    "ENVIRONMENT": ("environment", str),
    "CONSUMER_KEY": ("consumer_key", str),
    "CONSUMER_SECRET": ("consumer_secret", str),
    "SHORTCODE": ("shortcode", str),
    "API_VERSION": ("api_version", str),
    "RESPONSE_TYPE": ("response_type", str),
    "CALLBACK_TOKEN": ("callback_token", str),
    "CALLBACK_BASE_URL": ("callback_base_url", str),
    "VALIDATE_ACCOUNT": ("validate_account", bool),
    "ALLOWED_IPS": ("allowed_ips", list),
    "TRUST_X_FORWARDED_FOR": ("trust_x_forwarded_for", bool),
    "TIMEOUT": ("timeout", int),
}
FIELD_TO_KEY = {field: key for key, (field, _) in FIELDS.items()}
SECRET_KEYS = {"CONSUMER_SECRET", "CALLBACK_TOKEN"}
REQUIRED_KEYS = ("CONSUMER_KEY", "CONSUMER_SECRET", "SHORTCODE", "CALLBACK_TOKEN")


def parse_ips(value):
    if isinstance(value, (list, tuple)):
        items = value
    else:
        items = re.split(r"[\s,]+", value or "")
    return [item.strip() for item in items if item.strip()]


def invalid_ips(value):
    bad = []
    for item in parse_ips(value):
        try:
            ipaddress.ip_address(item)
        except ValueError:
            bad.append(item)
    return bad


def _cast(kind, raw):
    if kind is bool:
        return str(raw).strip().lower() in {"1", "true", "yes", "on"}
    if kind is int:
        try:
            return int(raw)
        except (TypeError, ValueError):
            return 30
    if kind is list:
        return parse_ips(raw)
    return str(raw).strip()


def env_overrides():
    """Values from MPESA_* environment variables (already type-cast)."""
    raw = getattr(settings, "MPESA_ENV_OVERRIDES", {}) or {}
    return {key: _cast(FIELDS[key][1], value) for key, value in raw.items() if key in FIELDS}


def env_var_name(key):
    return getattr(settings, "MPESA_ENV_VARS", {}).get(key, f"MPESA_{key}")


def get_config():
    from .models import MpesaConfig

    obj = MpesaConfig.load()
    cfg = {key: _cast(kind, getattr(obj, field)) if kind is list else getattr(obj, field)
           for key, (field, kind) in FIELDS.items()}
    overrides = env_overrides()
    cfg.update(overrides)
    cfg["LOCKED"] = set(overrides)
    cfg["MISSING"] = [key for key in REQUIRED_KEYS if not cfg[key]]
    # Fully set up and switched on: payments are applied automatically.
    cfg["ENABLED"] = bool(cfg["ACTIVE"]) and not cfg["MISSING"]
    return cfg
