from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("corporate/", views.corporate, name="corporate"),
    path("contact/", views.contact, name="contact"),
    path("faq/", views.faq, name="faq"),
    path("privacy/", views.legal, {"page": "privacy"}, name="privacy"),
    path("terms/", views.legal, {"page": "terms"}, name="terms"),
    path("certificates/", views.certificate_verify, name="verify"),
    path("certificates/<str:certificate_id>/", views.certificate_detail, name="certificate"),
]
