from django import forms
from django.contrib.auth import password_validation
from django.db import transaction

from accounts.models import User
from services.models import Service

from .models import EmployeeProfile, Organisation


class OrganisationRegistrationForm(forms.Form):
    name = forms.CharField(label="Organisation / Company Name", max_length=200,
                           widget=forms.TextInput(attrs={"placeholder": "East Africa Commercial SACCO"}))
    industry = forms.ChoiceField(choices=Organisation.Industry.choices)
    country = forms.CharField(max_length=80, initial="Kenya")
    coordinator_name = forms.CharField(label="Training Coordinator Name", max_length=150)
    phone = forms.CharField(max_length=30)
    email = forms.EmailField(label="Corporate Admin Email")
    password = forms.CharField(label="Create Password (min 8 chars)", strip=False,
                               widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password"):
            try:
                password_validation.validate_password(
                    cleaned["password"], User(email=cleaned.get("email", ""), full_name=cleaned.get("coordinator_name", ""))
                )
            except forms.ValidationError as exc:
                self.add_error("password", exc)
        return cleaned

    @transaction.atomic
    def save(self):
        data = self.cleaned_data
        user = User.objects.create_user(
            email=data["email"], password=data["password"], full_name=data["coordinator_name"].strip(),
            phone=data["phone"].strip(), role=User.Role.ORG_ADMIN,
        )
        return Organisation.objects.create(
            name=data["name"].strip(), industry=data["industry"], country=data["country"].strip(),
            phone=data["phone"].strip(), coordinator=user,
        )


class AddEmployeeForm(forms.Form):
    full_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    phone = forms.CharField(max_length=30, required=False)
    department = forms.CharField(max_length=120, required=False)
    job_title = forms.CharField(max_length=120, required=False)
    service = forms.ModelChoiceField(
        label="Enrol in (optional)", queryset=Service.objects.none(), required=False, empty_label="— Not yet —"
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["service"].queryset = Service.objects.active().filter(accepts_enrolment=True)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("This email already has an account. Ask them to share a different work email.")
        return email


class EnrolEmployeeForm(forms.Form):
    employee = forms.ModelChoiceField(queryset=EmployeeProfile.objects.none())
    service = forms.ModelChoiceField(queryset=Service.objects.none())

    def __init__(self, organisation, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["employee"].queryset = organisation.employees.select_related("user").filter(user__is_active=True)
        self.fields["employee"].label_from_instance = lambda e: f"{e.user.full_name} ({e.user.email})"
        self.fields["service"].queryset = Service.objects.active().filter(accepts_enrolment=True)
