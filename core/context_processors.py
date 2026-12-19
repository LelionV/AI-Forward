from .models import SiteSettings


def site(request):
    """Branding and footer navigation available in every template."""
    from payments.conf import get_config
    from services.models import Service

    mpesa = get_config()

    return {
        "site": SiteSettings.load(),
        "footer_services": Service.objects.on_programmes_page().only("title", "slug", "code")[:6],
        # Daraja C2B: payments to the Paybill are confirmed automatically when enabled
        "mpesa_auto": mpesa["ENABLED"],
        "mpesa_shortcode": mpesa["SHORTCODE"],
    }
