from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.translation import gettext_lazy as _

from core import notifications

from .models import StudentProfile, User


class StudentProfileInline(admin.StackedInline):
    model = StudentProfile
    can_delete = False
    fk_name = "user"
    readonly_fields = ("student_id", "reviewed_by", "reviewed_at", "created_at")
    extra = 0


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ("-date_joined",)
    list_display = ("email", "full_name", "role", "is_staff", "is_active", "date_joined")
    list_filter = ("role", "is_staff", "is_active")
    search_fields = ("email", "full_name", "phone", "student_profile__student_id")
    inlines = [StudentProfileInline]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (_("Personal info"), {"fields": ("full_name", "phone", "role")}),
        (_("Permissions"), {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        (_("Important dates"), {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "full_name", "role", "password1", "password2")}),
    )


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("student_id", "name", "email", "background", "preferred_mode", "status", "created_at")
    list_filter = ("status", "background", "preferred_mode", "country")
    search_fields = ("student_id", "user__full_name", "user__email", "user__phone")
    readonly_fields = ("student_id", "reviewed_by", "reviewed_at", "created_at", "updated_at")
    list_select_related = ("user",)
    actions = ["approve_selected", "reject_selected"]

    @admin.display(ordering="user__full_name")
    def name(self, obj):
        return obj.user.full_name

    @admin.display(ordering="user__email")
    def email(self, obj):
        return obj.user.email

    @admin.action(description="Approve selected students")
    def approve_selected(self, request, queryset):
        count = 0
        for profile in queryset.exclude(status=StudentProfile.Status.APPROVED):
            profile.set_status(StudentProfile.Status.APPROVED, request.user)
            notifications.student_status_changed(profile, request)
            count += 1
        self.message_user(request, f"Approved {count} student(s).", messages.SUCCESS)

    @admin.action(description="Reject selected students")
    def reject_selected(self, request, queryset):
        count = 0
        for profile in queryset.exclude(status=StudentProfile.Status.REJECTED):
            profile.set_status(StudentProfile.Status.REJECTED, request.user)
            notifications.student_status_changed(profile, request)
            count += 1
        self.message_user(request, f"Rejected {count} student(s).", messages.WARNING)
