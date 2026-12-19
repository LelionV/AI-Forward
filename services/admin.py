from django.contrib import admin

from .models import Service, ServiceCategory, Unit


class UnitInline(admin.StackedInline):
    model = Unit
    extra = 0
    fields = (("order", "title", "hours"), "summary", "learning_outcomes", "content", "resource_url")


@admin.register(ServiceCategory)
class ServiceCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "placement", "order", "is_active")
    list_editable = ("order", "is_active")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "category", "fee", "duration_weeks", "is_active", "accepts_enrolment", "order")
    list_filter = ("category", "is_active", "accepts_enrolment")
    list_editable = ("is_active", "accepts_enrolment", "order")
    search_fields = ("code", "title", "subtitle")
    prepopulated_fields = {"slug": ("code", "title")}
    inlines = [UnitInline]
