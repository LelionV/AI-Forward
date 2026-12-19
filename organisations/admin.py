from django.contrib import admin

from .models import EmployeeProfile, Organisation


class EmployeeInline(admin.TabularInline):
    model = EmployeeProfile
    extra = 0
    raw_id_fields = ("user",)


@admin.register(Organisation)
class OrganisationAdmin(admin.ModelAdmin):
    list_display = ("name", "industry", "country", "coordinator", "status", "created_at")
    list_filter = ("status", "industry", "country")
    search_fields = ("name", "coordinator__email", "coordinator__full_name")
    inlines = [EmployeeInline]


@admin.register(EmployeeProfile)
class EmployeeProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "organisation", "department", "job_title")
    list_filter = ("organisation",)
    search_fields = ("user__full_name", "user__email")
