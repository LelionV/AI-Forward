from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.db import transaction

from services.models import Service

from .models import StudentProfile, User


class EmailAuthenticationForm(AuthenticationForm):
    username = forms.EmailField(
        label="Email Address",
        widget=forms.EmailInput(attrs={"autofocus": True, "placeholder": "you@example.com", "autocomplete": "email"}),
    )
    password = forms.CharField(
        label="Password", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "current-password"})
    )

    error_messages = {
        "invalid_login": "That email and password don't match an account. Please try again.",
        "inactive": "This account has been deactivated. Contact admissions for help.",
    }

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()


class StudentRegistrationForm(forms.Form):
    full_name = forms.CharField(label="Full Legal Name", max_length=150,
                                widget=forms.TextInput(attrs={"placeholder": "Amina Njeri Kamau", "autocomplete": "name"}))
    email = forms.EmailField(label="Email Address",
                             widget=forms.EmailInput(attrs={"placeholder": "amina@example.com", "autocomplete": "email"}))
    phone = forms.CharField(label="Phone Number", max_length=30,
                            widget=forms.TextInput(attrs={"placeholder": "+254 712 345 678", "autocomplete": "tel"}))
    country = forms.CharField(max_length=80, initial="Kenya")
    city = forms.CharField(label="City / Town", max_length=80,
                           widget=forms.TextInput(attrs={"placeholder": "Nairobi"}))
    background = forms.ChoiceField(choices=StudentProfile.Background.choices, initial=StudentProfile.Background.UNIVERSITY)
    preferred_mode = forms.ChoiceField(label="Preferred Mode", choices=StudentProfile.Mode.choices)
    service = forms.ModelChoiceField(
        label="Selected Training Level", queryset=Service.objects.none(), empty_label=None
    )
    password1 = forms.CharField(label="Create Password (min 8 chars)", strip=False,
                                widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label="Confirm Password", strip=False,
                                widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    agree = forms.BooleanField(label="I agree to the Terms and Privacy Policy", required=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Service.objects.on_programmes_page().filter(accepts_enrolment=True)
        self.fields["service"].queryset = qs
        self.fields["service"].label_from_instance = lambda s: f"{s.title.upper()} ({s.currency} {s.fee:,.0f})"
        if not qs.exists():
            self.fields["service"].required = False

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists. Try signing in instead.")
        return email

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "The two passwords don't match.")
        if p1:
            temp_user = User(email=cleaned.get("email", ""), full_name=cleaned.get("full_name", ""))
            try:
                password_validation.validate_password(p1, temp_user)
            except forms.ValidationError as exc:
                self.add_error("password1", exc)
        service = cleaned.get("service")
        if service and not service.is_open:
            self.add_error("service", "This programme is not taking new enrolments right now.")
        return cleaned

    @transaction.atomic
    def save(self, auto_approve=False):
        from learning.models import Enrollment

        data = self.cleaned_data
        user = User.objects.create_user(
            email=data["email"], password=data["password1"],
            full_name=data["full_name"].strip(), phone=data["phone"].strip(), role=User.Role.STUDENT,
        )
        profile = StudentProfile.objects.create(
            user=user, country=data["country"].strip(), city=data["city"].strip(),
            background=data["background"], preferred_mode=data["preferred_mode"],
            status=StudentProfile.Status.APPROVED if auto_approve else StudentProfile.Status.PENDING,
        )
        service = data.get("service")
        if service:
            enrollment = Enrollment.objects.create(
                student=user, service=service, mode=data["preferred_mode"], amount_due=service.fee,
            )
            if auto_approve and service.auto_approve_enrolment:
                enrollment.approve()
        return user, profile


class AccountForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["full_name", "phone"]
        labels = {"full_name": "Full Name", "phone": "Phone Number"}


class ProfileForm(forms.ModelForm):
    class Meta:
        model = StudentProfile
        fields = ["country", "city", "background", "preferred_mode", "date_of_birth", "bio"]
        labels = {"city": "City / Town", "bio": "Short bio (optional)"}
        widgets = {
            "date_of_birth": forms.DateInput(attrs={"type": "date"}),
            "bio": forms.Textarea(attrs={"rows": 3}),
        }
