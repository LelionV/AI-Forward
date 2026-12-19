from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse_lazy

from core import notifications
from core.models import SiteSettings

from .forms import AccountForm, EmailAuthenticationForm, ProfileForm, StudentRegistrationForm


def register(request):
    if request.user.is_authenticated:
        return redirect("accounts:after_login")
    site = SiteSettings.load()
    if not site.registration_open:
        return render(request, "accounts/registration_closed.html")

    initial = {}
    if request.GET.get("service"):
        initial["service"] = request.GET["service"]

    form = StudentRegistrationForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        user, profile = form.save(auto_approve=site.auto_approve_students)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        notifications.student_registered(profile, request)
        notifications.notify_admins(
            "New student registration",
            f"{user.full_name} ({user.email}) registered as {profile.student_id}. Review it in the management portal.",
        )
        messages.success(request, f"Welcome! Your Student ID is {profile.student_id}.")
        return redirect("learning:dashboard")
    return render(request, "accounts/register.html", {"form": form})


class PortalLoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["admin_tab"] = self.request.GET.get("as") == "admin"
        return ctx


@login_required
def after_login(request):
    """Send each kind of user to their own portal."""
    user = request.user
    if user.is_staff:
        return redirect("portal:overview")
    if hasattr(user, "coordinated_organisation"):
        return redirect("organisations:dashboard")
    return redirect("learning:dashboard")


@login_required
def profile(request):
    user = request.user
    student_profile = getattr(user, "student_profile", None)
    account_form = AccountForm(request.POST or None, instance=user, prefix="account")
    profile_form = ProfileForm(request.POST or None, instance=student_profile, prefix="profile") if student_profile else None

    if request.method == "POST":
        forms_ok = account_form.is_valid() and (profile_form is None or profile_form.is_valid())
        if forms_ok:
            account_form.save()
            if profile_form:
                profile_form.save()
            messages.success(request, "Your profile has been updated.")
            return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {
        "account_form": account_form, "profile_form": profile_form, "student_profile": student_profile,
    })


class PasswordChange(auth_views.PasswordChangeView):
    template_name = "registration/password_change_form.html"
    success_url = reverse_lazy("accounts:password_change_done")


class PasswordReset(auth_views.PasswordResetView):
    template_name = "registration/password_reset_form.html"
    email_template_name = "registration/password_reset_email.txt"
    subject_template_name = "registration/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")


class PasswordResetConfirm(auth_views.PasswordResetConfirmView):
    template_name = "registration/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")
