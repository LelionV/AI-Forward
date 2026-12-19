from django.contrib import admin

from .models import Certificate, Enrollment, UnitProgress


class UnitProgressInline(admin.TabularInline):
    model = UnitProgress
    extra = 0


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ("student", "service", "mode", "status", "payment_status", "amount_due", "created_at")
    list_filter = ("status", "payment_status", "mode", "service")
    search_fields = ("student__full_name", "student__email", "payment_reference", "student__student_profile__student_id")
    list_select_related = ("student", "service")
    readonly_fields = ("created_at", "approved_at", "completed_at", "payment_submitted_at", "payment_confirmed_at")
    inlines = [UnitProgressInline]


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = ("certificate_id", "student_name", "service_code", "issued_at", "is_revoked")
    list_filter = ("is_revoked",)
    search_fields = ("certificate_id", "enrollment__student__full_name", "enrollment__student__student_profile__student_id")
    readonly_fields = ("certificate_id",)

    @admin.display(description="Student")
    def student_name(self, obj):
        return obj.enrollment.student.full_name

    @admin.display(description="Service")
    def service_code(self, obj):
        return obj.enrollment.service.code
