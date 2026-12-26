from django import forms
from django.urls import path

from core.models import FAQ, Announcement, LeadershipMember
from services.models import ServiceCategory

from . import views
from .crud import crud_urls

app_name = "portal"

urlpatterns = [
    path("", views.overview, name="overview"),

    # Students
    path("students/", views.student_list, name="students"),
    path("students/bulk/", views.student_bulk, name="students_bulk"),
    path("students/<int:pk>/", views.student_detail, name="student_detail"),
    path("students/<int:pk>/action/", views.student_action, name="student_action"),

    # Services
    path("services/", views.service_list, name="services"),
    path("services/new/", views.service_create, name="service_create"),
    path("services/<int:pk>/edit/", views.service_edit, name="service_edit"),
    path("services/<int:pk>/toggle/", views.service_toggle, name="service_toggle"),
    path("services/<int:pk>/delete/", views.service_delete, name="service_delete"),

    # Enrolments, payments & certificates
    path("enrolments/", views.enrollment_list, name="enrollments"),
    path("enrolments/<int:pk>/action/", views.enrollment_action, name="enrollment_action"),
    path("certificates/", views.certificate_list, name="certificates"),
    path("certificates/<int:pk>/action/", views.certificate_action, name="certificate_action"),

    # M-PESA (Daraja C2B)
    path("mpesa/", views.mpesa_list, name="mpesa"),
    path("mpesa/<int:pk>/action/", views.mpesa_action, name="mpesa_action"),
    path("mpesa/settings/", views.mpesa_settings, name="mpesa_settings"),
    path("mpesa/settings/action/", views.mpesa_settings_action, name="mpesa_settings_action"),

    # Organisations
    path("organisations/", views.organisation_list, name="organisations"),
    path("organisations/<int:pk>/", views.organisation_detail, name="organisation_detail"),
    path("organisations/<int:pk>/action/", views.organisation_action, name="organisation_action"),

    # Inbox
    path("inbox/", views.inbox, name="inbox"),
    path("inbox/messages/<int:pk>/", views.message_detail, name="message_detail"),
    path("inbox/messages/<int:pk>/action/", views.message_action, name="message_action"),
    path("inbox/inquiries/<int:pk>/status/", views.inquiry_status, name="inquiry_status"),

    # Settings
    path("settings/", views.site_settings, name="settings"),
    path("settings/email/", views.email_settings, name="email_settings"),
    path("settings/email/test/", views.email_test, name="email_test"),
]

urlpatterns += crud_urls(
    "categories", ServiceCategory,
    fields=["name", "description", "placement", "order", "is_active"],
    columns=[("Name", "name"), ("Shown on", "placement"), ("Order", "order"), ("Active", "is_active")],
    title="Service category", plural="Service categories",
    help_text="Categories group your services and decide which public page lists them.",
    widgets={"description": forms.Textarea(attrs={"rows": 3})},
)
urlpatterns += crud_urls(
    "faqs", FAQ,
    fields=["question", "answer", "order", "is_active"],
    columns=[("Question", "question"), ("Order", "order"), ("Active", "is_active")],
    title="FAQ", plural="FAQs", help_text="Questions shown on the public Help Centre page.",
    widgets={"answer": forms.Textarea(attrs={"rows": 5})},
)
urlpatterns += crud_urls(
    "announcements", Announcement,
    fields=["title", "body", "audience", "is_published"],
    columns=[("Title", "title"), ("Audience", "audience"), ("Published", "is_published"), ("Created", "created_at")],
    title="Announcement", plural="Announcements", help_text="Notices shown on learner dashboards.",
    widgets={"body": forms.Textarea(attrs={"rows": 5})},
)
urlpatterns += crud_urls(
    "leadership", LeadershipMember,
    fields=["name", "role", "photo", "bio", "contact", "order", "is_active", "show_in_footer", "signs_certificates"],
    columns=[("Name", "name"), ("Role", "role"), ("Order", "order"), ("On website", "is_active")],
    title="Leader", plural="Leadership", help_text="People, roles and photos shown on the About page.",
    widgets={"bio": forms.Textarea(attrs={"rows": 4})},
)
