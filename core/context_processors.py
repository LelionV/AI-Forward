from .models import SiteSettings


def site(request):
    """Branding and footer navigation available in every template."""
    from services.models import Service

    return {
        "site": SiteSettings.load(),
        "footer_services": Service.objects.on_programmes_page().only("title", "slug", "code")[:6],
    }
