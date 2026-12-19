from django.urls import path

from . import views

app_name = "payments"

# Daraja rejects URLs containing "mpesa", "safaricom", "exe", "cmd", "sql" or "query",
# so these paths deliberately avoid those words.
urlpatterns = [
    path("c2b/<str:token>/confirmation/", views.c2b_confirmation, name="c2b_confirmation"),
    path("c2b/<str:token>/validation/", views.c2b_validation, name="c2b_validation"),
]
