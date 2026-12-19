from django import forms

from .models import ContactMessage, CorporateInquiry


class HoneypotMixin(forms.Form):
    """Hidden field that humans leave empty; simple bots fill it in."""

    website_url = forms.CharField(required=False, widget=forms.HiddenInput)

    def clean_website_url(self):
        if self.cleaned_data.get("website_url"):
            raise forms.ValidationError("Spam detected.")
        return ""


class ContactForm(HoneypotMixin, forms.ModelForm):
    class Meta:
        model = ContactMessage
        fields = ["name", "email", "phone", "subject", "message"]
        labels = {"name": "Full Name", "email": "Email Address", "phone": "Phone (Optional)"}
        widgets = {"message": forms.Textarea(attrs={"rows": 5})}


class CorporateInquiryForm(HoneypotMixin, forms.ModelForm):
    class Meta:
        model = CorporateInquiry
        fields = ["full_name", "organisation", "email", "phone", "scope"]
        labels = {
            "full_name": "Your Full Name",
            "organisation": "Organisation Name",
            "email": "Work Email",
            "phone": "Phone Number",
        }
        widgets = {
            "full_name": forms.TextInput(attrs={"placeholder": "Jane Wanjiku"}),
            "organisation": forms.TextInput(attrs={"placeholder": "Savannah Logistics Ltd"}),
            "email": forms.EmailInput(attrs={"placeholder": "jane@company.co.ke"}),
            "phone": forms.TextInput(attrs={"placeholder": "+254 700 000 000"}),
            "scope": forms.Textarea(attrs={
                "rows": 4,
                "placeholder": "Share number of employees, preferred training level (1–4), and online or on-site preference...",
            }),
        }
