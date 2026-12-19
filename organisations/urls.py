from django.urls import path

from . import views

app_name = "organisations"

urlpatterns = [
    path("portal/", views.portal, name="portal"),
    path("", views.dashboard, name="dashboard"),
    path("employees/add/", views.add_employee, name="add_employee"),
    path("employees/enrol/", views.enrol_employee, name="enrol_employee"),
    path("employees/<int:pk>/toggle/", views.toggle_employee, name="toggle_employee"),
    path("report.csv", views.export_report, name="export"),
]
