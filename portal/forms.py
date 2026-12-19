from django import forms

from core.models import SiteSettings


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
            "founder_bio": forms.Textarea(attrs={"rows": 3}),
            "ceo_bio": forms.Textarea(attrs={"rows": 3}),
            "privacy_policy": forms.Textarea(attrs={"rows": 8, "placeholder": "Separate paragraphs with a blank line."}),
            "terms_and_conditions": forms.Textarea(attrs={"rows": 8, "placeholder": "Separate paragraphs with a blank line."}),
        }

    SECTIONS = [
        ("Branding", ["site_name", "tagline", "short_description"]),
        ("Home page", ["hero_eyebrow", "hero_title", "hero_subtitle", "hero_image"]),
        ("About page", ["about_intro", "mission", "vision", "about_image", "founder_name", "founder_bio", "ceo_name", "ceo_bio"]),
        ("Contact details", ["contact_email", "contact_phone", "website", "location"]),
        ("Payments", ["mpesa_paybill", "mpesa_account_hint"]),
        ("Registration", ["registration_open", "auto_approve_students"]),
        ("Legal pages", ["privacy_policy", "terms_and_conditions"]),
    ]

    def sections(self):
        return [(title, [self[name] for name in names]) for title, names in self.SECTIONS]


class ReviewNoteForm(forms.Form):
    note = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))
