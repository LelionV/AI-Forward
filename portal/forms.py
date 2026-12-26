from django import forms

from django.core.validators import validate_email

from core.models import NotificationConfig, SiteSettings


class SiteSettingsForm(forms.ModelForm):
    class Meta:
        model = SiteSettings
        exclude = ["updated_at"]
        widgets = {
            "short_description": forms.Textarea(attrs={"rows": 2}),
            "hero_subtitle": forms.Textarea(attrs={"rows": 3}),
            "about_intro": forms.Textarea(attrs={"rows": 3}),
            "mission": forms.Textarea(attrs={"rows": 2}),
            "vision": forms.Textarea(attrs={"rows": 2}),
            "privacy_policy": forms.Textarea(attrs={"rows": 8, "placeholder": "Separate paragraphs with a blank line."}),
            "terms_and_conditions": forms.Textarea(attrs={"rows": 8, "placeholder": "Separate paragraphs with a blank line."}),
        }

    SECTIONS = [
        ("Branding", ["site_name", "tagline", "short_description"]),
        ("Home page", ["hero_eyebrow", "hero_title", "hero_subtitle", "hero_image"]),
        ("About page", ["about_intro", "mission", "vision", "about_image"]),
        ("Contact details", ["contact_email", "contact_phone", "website", "location"]),
        ("Payments", ["mpesa_paybill", "mpesa_account_hint"]),
        ("Registration", ["registration_open", "auto_approve_students"]),
        ("Legal pages", ["privacy_policy", "terms_and_conditions"]),
    ]

    def sections(self):
        return [(title, [self[name] for name in names]) for title, names in self.SECTIONS]


class ReviewNoteForm(forms.Form):
    note = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))


class NotificationConfigForm(forms.ModelForm):
    """The password is write-only: leave it blank to keep the saved one."""

    password = forms.CharField(
        label="Password", required=False, strip=False,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}),
    )

    class Meta:
        model = NotificationConfig
        fields = [
            "smtp_host", "smtp_port", "security", "username", "password", "from_name", "from_email", "admin_emails",
            "registered_student", "registered_admin", "accepted_student", "accepted_admin",
            "rejected_student", "rejected_admin",
        ]
        widgets = {"admin_emails": forms.Textarea(attrs={"rows": 3})}

    SECTIONS = [
        ("Email server", ["smtp_host", "smtp_port", "security", "username", "password"]),
        ("Sender and admins", ["from_name", "from_email", "admin_emails"]),
        ("When someone registers", ["registered_student", "registered_admin"]),
        ("When someone is accepted", ["accepted_student", "accepted_admin"]),
        ("When someone is rejected", ["rejected_student", "rejected_admin"]),
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.password:
            self.fields["password"].help_text = "A password is saved. Leave blank to keep it."

    def sections(self):
        return [(title, [self[name] for name in names]) for title, names in self.SECTIONS]

    def clean_password(self):
        return self.cleaned_data.get("password") or self.instance.password

    def clean_admin_emails(self):
        value = self.cleaned_data.get("admin_emails", "")
        for address in value.replace(",", "\n").splitlines():
            if address.strip():
                validate_email(address.strip())
        return value

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("smtp_host") and not cleaned.get("from_email"):
            self.add_error("from_email", "Enter the address your emails are sent from.")
        return cleaned
