import re

from django import forms

from .models import Enrollment


class EnrollForm(forms.Form):
    mode = forms.ChoiceField(label="How would you like to attend?", widget=forms.RadioSelect)

    def __init__(self, service, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Individual students choose online or physical; corporate seats go through organisations.
        choices = [(k, v) for k, v in service.delivery_modes if k != "corporate"] or [("online", "Online")]
        self.fields["mode"].choices = choices
        self.fields["mode"].initial = choices[0][0]


class PaymentSubmissionForm(forms.ModelForm):
    class Meta:
        model = Enrollment
        fields = ["payment_reference", "payment_phone"]
        labels = {
            "payment_reference": "M-PESA transaction code",
            "payment_phone": "Phone number used to pay",
        }
        widgets = {
            "payment_reference": forms.TextInput(attrs={"placeholder": "e.g. SLK4H7XQ2P", "style": "text-transform:uppercase"}),
            "payment_phone": forms.TextInput(attrs={"placeholder": "+254 712 345 678"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["payment_reference"].required = True

    def clean_payment_reference(self):
        code = self.cleaned_data["payment_reference"].strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{8,12}", code):
            raise forms.ValidationError("Enter the 10-character code from your M-PESA confirmation SMS.")
        clash = Enrollment.objects.filter(payment_reference=code).exclude(pk=self.instance.pk).exists()
        if clash:
            raise forms.ValidationError("This transaction code has already been submitted.")
        from payments.models import MpesaTransaction

        tx = MpesaTransaction.objects.filter(trans_id=code).first()
        if tx and tx.is_applied:
            raise forms.ValidationError("This M-PESA receipt has already been applied.")
        if tx and tx.status == MpesaTransaction.Status.IGNORED:
            raise forms.ValidationError("This M-PESA receipt can't be used for tuition. Contact admissions.")
        return code
