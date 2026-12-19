from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "AI Forward Africa — Database Admin"
admin.site.site_title = "AI Forward Africa Admin"
admin.site.index_title = "Raw data administration"

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("programmes/", include("services.urls")),
    path("dashboard/", include("learning.urls")),
    path("organisation/", include("organisations.urls")),
    path("manage/", include("portal.urls")),
    path("payments/", include("payments.urls")),
    path("", include("core.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler404 = "core.views.error_404"
handler500 = "core.views.error_500"
