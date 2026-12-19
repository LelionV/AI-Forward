import secrets

from django.conf import settings
from django.core.cache import cache
from django.db import models
from django.utils import timezone


def new_callback_token():
    # Hex only, so the token can never contain a word Daraja bans in callback URLs.
    return secrets.token_hex(24)


class MpesaConfig(models.Model):
    """Daraja C2B settings edited in the management portal (single row)."""

    CACHE_KEY = "mpesa_config"

    class Environment(models.TextChoices):
        SANDBOX = "sandbox", "Sandbox (testing)"
        PRODUCTION = "production", "Production (live money)"

    class ApiVersion(models.TextChoices):
        V2 = "v2", "v2 (payer phone masked, recommended)"
        V1 = "v1", "v1"

    class ResponseType(models.TextChoices):
        COMPLETED = "Completed", "Completed: accept the payment"
        CANCELLED = "Cancelled", "Cancelled: refuse the payment"

    is_active = models.BooleanField(
        "Automatic confirmation", default=False,
        help_text="When on, payments Safaricom confirms are applied to enrolments automatically.",
    )
    environment = models.CharField(max_length=20, choices=Environment.choices, default=Environment.SANDBOX)
    consumer_key = models.CharField(max_length=200, blank=True)
    consumer_secret = models.CharField(max_length=200, blank=True)
    shortcode = models.CharField("Paybill number", max_length=20, blank=True)
    api_version = models.CharField("C2B API version", max_length=4, choices=ApiVersion.choices, default=ApiVersion.V2)
    response_type = models.CharField(
        "If the validation URL can't be reached", max_length=12, choices=ResponseType.choices,
        default=ResponseType.COMPLETED,
    )
    callback_token = models.CharField(max_length=64, default=new_callback_token)
    callback_base_url = models.URLField(
        "Public site address", blank=True,
        help_text="e.g. https://aiforwardafrica.com. Leave blank to use the address you're browsing on.",
    )
    validate_account = models.BooleanField(
        "Reject unknown account numbers", default=False,
        help_text="Only works once Safaricom enables external validation on your Paybill.",
    )
    allowed_ips = models.TextField(
        "Allowed callback IPs", blank=True,
        help_text="One IP per line (or comma separated). Leave empty to accept callbacks from any IP.",
    )
    trust_x_forwarded_for = models.BooleanField(
        "Behind a proxy (trust X-Forwarded-For)", default=False,
        help_text="Tick when Nginx or a load balancer sits in front of Django.",
    )
    timeout = models.PositiveSmallIntegerField("Request timeout (seconds)", default=30)

    # Status of the last checks run from the settings page
    last_check_at = models.DateTimeField(null=True, blank=True)
    last_check_ok = models.BooleanField(null=True)
    last_check_message = models.TextField(blank=True)
    registered_at = models.DateTimeField(null=True, blank=True)
    registered_confirmation_url = models.URLField(max_length=300, blank=True)
    registered_validation_url = models.URLField(max_length=300, blank=True)
    register_response = models.TextField(blank=True)

    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "M-PESA settings"
        verbose_name_plural = "M-PESA settings"

    def __str__(self):
        return "M-PESA settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(self.CACHE_KEY)

    def delete(self, *args, **kwargs):
        pass  # never deleted

    @classmethod
    def load(cls):
        obj = cache.get(cls.CACHE_KEY)
        if obj is None:
            obj, _ = cls.objects.get_or_create(pk=1)
            cache.set(cls.CACHE_KEY, obj, 300)
        return obj

    def record_check(self, ok, message):
        self.last_check_at, self.last_check_ok, self.last_check_message = timezone.now(), ok, str(message)[:2000]
        self.save(update_fields=["last_check_at", "last_check_ok", "last_check_message"])

    def record_registration(self, confirmation_url, validation_url, response):
        self.registered_at = timezone.now()
        self.registered_confirmation_url = confirmation_url
        self.registered_validation_url = validation_url
        self.register_response = str(response)[:2000]
        self.save(update_fields=["registered_at", "registered_confirmation_url", "registered_validation_url",
                                 "register_response"])


class MpesaTransaction(models.Model):
    """One C2B payment posted by Safaricom to the confirmation URL."""

    class Status(models.TextChoices):
        RECEIVED = "received", "Received"
        MATCHED = "matched", "Applied"
        PARTIAL = "partial", "Applied (part payment)"
        OVERPAID = "overpaid", "Applied (overpaid)"
        UNMATCHED = "unmatched", "Needs review"
        IGNORED = "ignored", "Ignored"

    APPLIED = (Status.MATCHED, Status.PARTIAL, Status.OVERPAID)
    NEEDS_REVIEW = (Status.RECEIVED, Status.UNMATCHED)

    trans_id = models.CharField("M-PESA receipt", max_length=30, unique=True)
    transaction_type = models.CharField(max_length=40, blank=True)
    trans_time = models.DateTimeField(null=True, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    business_short_code = models.CharField(max_length=20, blank=True)
    bill_ref_number = models.CharField("Account number", max_length=64, blank=True, db_index=True)
    invoice_number = models.CharField(max_length=64, blank=True)
    org_account_balance = models.CharField(max_length=40, blank=True)
    third_party_trans_id = models.CharField(max_length=64, blank=True)
    msisdn = models.CharField("Phone", max_length=128, blank=True, help_text="Masked or hashed by Safaricom on API v2.")
    payer_name = models.CharField(max_length=150, blank=True)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RECEIVED, db_index=True)
    enrollment = models.ForeignKey(
        "learning.Enrollment", null=True, blank=True, on_delete=models.SET_NULL, related_name="mpesa_transactions"
    )
    note = models.TextField(blank=True)
    applied_at = models.DateTimeField(null=True, blank=True)
    applied_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="Empty when matched automatically.",
    )
    raw_payload = models.JSONField(default=dict, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at"]
        verbose_name = "M-PESA transaction"

    def __str__(self):
        return f"{self.trans_id} · KES {self.amount} · {self.bill_ref_number or 'no account'}"

    @property
    def is_applied(self):
        return self.status in self.APPLIED
