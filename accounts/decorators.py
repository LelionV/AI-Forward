"""Access-control decorators for the three portals."""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect


def staff_required(view_func):
    """Platform administrators only (is_staff)."""

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            messages.error(request, "That area is for administrators only.")
            return redirect("accounts:after_login")
        return view_func(request, *args, **kwargs)

    return wrapper


def superuser_required(view_func):
    """Platform owners only: used for settings that hold payment credentials."""

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_superuser:
            messages.error(request, "Only a superuser can change payment settings.")
            return redirect("portal:overview" if request.user.is_staff else "accounts:after_login")
        return view_func(request, *args, **kwargs)

    return wrapper


def approved_learner_required(view_func):
    """Learners whose StudentProfile has been approved by an administrator."""

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        profile = getattr(request.user, "student_profile", None)
        if profile is None:
            return redirect("accounts:after_login")
        if not profile.is_approved:
            messages.warning(request, "Your account must be approved before you can do that.")
            return redirect("learning:dashboard")
        return view_func(request, *args, **kwargs)

    return wrapper


def org_admin_required(view_func):
    """Organisation coordinators who registered through the Employee Portal."""

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not hasattr(request.user, "coordinated_organisation"):
            messages.error(request, "That area is for organisation coordinators.")
            return redirect("accounts:after_login")
        return view_func(request, *args, **kwargs)

    return wrapper
