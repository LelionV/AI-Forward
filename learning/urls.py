from django.urls import path

from . import views

app_name = "learning"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("enrol/<slug:slug>/", views.enroll, name="enroll"),
    path("enrolments/<int:pk>/", views.enrollment_detail, name="enrollment"),
    path("enrolments/<int:pk>/units/<int:unit_pk>/", views.unit_detail, name="unit"),
    path("enrolments/<int:pk>/units/<int:unit_pk>/toggle/", views.toggle_unit, name="toggle_unit"),
    path("enrolments/<int:pk>/payment/", views.submit_payment, name="submit_payment"),
    path("enrolments/<int:pk>/withdraw/", views.cancel_enrollment, name="cancel"),
]
