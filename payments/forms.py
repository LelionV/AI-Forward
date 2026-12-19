from django import forms
from django.urls import reverse

from . import daraja
from .conf import FIELD_TO_KEY, SECRET_KEYS, env_overrides, env_var_name, invalid_ips
from .models import MpesaConfig


class MpesaConfigForm(forms.ModelForm):
    """M-PESA settings form. The consumer secret is write-only: leave it blank to keep the saved one."""

    consumer_secret = forms.CharField(
        label="Consumer secret", required=False, strip=True,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}),
    )

    class Meta:
        model = MpesaConfig
        fields = [
            "is_active", "environment", "consumer_key", "consumer_secret", "shortcode", "api_version",
            "response_type", "callback_base_url", "validate_account", "allowed_ips", "trust_x_forwarded_for", "timeout",
        ]
        widgets = {
            "allowed_ips": forms.Textarea(attrs={"rows": 3, "placeholder": "196.201.214.200\n196.201.214.206"}),
            "consumer_key": forms.TextInput(attrs={"autocomplete": "off", "spellcheck": "false"}),
            "shortcode": forms.TextInput(attrs={"inputmode": "numeric", "placeholder": "e.g. 600984"}),
            "callback_base_url": forms.URLInput(attrs={"placeholder": "https://aiforwardafrica.com"}),
        }

    SECTIONS = [
        ("Daraja app credentials", "From your app on the Daraja developer portal.",
         ["environment", "consumer_key", "consumer_secret"]),
        ("Paybill", "Students pay this Paybill with their Student ID as the account number.",
         ["shortcode", "api_version", "response_type"]),
        ("Callbacks", "Where Safaricom sends payment confirmations.",
         ["callback_base_url", "validate_account"]),
        ("Security", "Daraja callbacks aren't signed. The secret token in the URL protects them; an IP allow-list adds a second check.",
         ["allowed_ips", "trust_x_forwarded_for", "timeout"]),
    ]

    def __init__(self, *args, request=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.request = request
        self.has_saved_secret = bool(self.instance.consumer_secret)
        self.fields["consumer_secret"].help_text = (
            "A secret is saved. Leave blank to keep it, or type a new one to replace it."
            if self.has_saved_secret else "Required before you can connect to Daraja."
        )
        # Needed to go live, but saving a half-finished setup is allowed, so don't label them "optional".
        for name in ("consumer_key", "consumer_secret", "shortcode"):
            self.fields[name].hide_optional = True
        overrides = env_overrides()
        self.locked = {}
        for name, field in self.fields.items():
            key = FIELD_TO_KEY.get(name)
            if key in overrides:
                field.disabled = True
                field.required = False
                shown = "hidden" if key in SECRET_KEYS else overrides[key]
                field.help_text = f"Set on the server by {env_var_name(key)} ({shown}). Change it there."
                self.locked[name] = env_var_name(key)

    def clean_consumer_secret(self):
        value = self.cleaned_data.get("consumer_secret", "")
        return value or self.instance.consumer_secret  # blank keeps the saved secret

    def clean_shortcode(self):
        value = (self.cleaned_data.get("shortcode") or "").strip()
        if value and not value.isdigit():
            raise forms.ValidationError("The Paybill number should contain digits only.")
        return value

    def clean_allowed_ips(self):
        value = self.cleaned_data.get("allowed_ips", "")
        bad = invalid_ips(value)
        if bad:
            raise forms.ValidationError(f"Not valid IP addresses: {', '.join(bad)}")
        return value

    def clean_callback_base_url(self):
        return (self.cleaned_data.get("callback_base_url") or "").rstrip("/")

    def clean(self):
        cleaned = super().clean()
        overrides = env_overrides()

        def effective(name):
            key = FIELD_TO_KEY[name]
            return overrides[key] if key in overrides else cleaned.get(name)

        if effective("is_active"):
            missing = [self.fields[n].label for n in ("consumer_key", "consumer_secret", "shortcode") if not effective(n)]
            if missing:
                self.add_error("is_active", f"Fill in {', '.join(missing)} before switching automatic confirmation on.")

        base = effective("callback_base_url")
        if base:
            url = base + reverse("payments:c2b_confirmation", args=[self.instance.callback_token or "token"])
            try:
                daraja.check_callback_url(url, environment=effective("environment"))
            except daraja.DarajaError as exc:
                self.add_error("callback_base_url", str(exc).split("\n")[0])
        return cleaned


class SimulateForm(forms.Form):
    account = forms.CharField(label="Account number", initial="AFA-2026-0001", max_length=40)
    amount = forms.IntegerField(min_value=1, max_value=150000, initial=1)
    phone = forms.CharField(label="Test phone (MSISDN)", initial="254708374149", max_length=15)
