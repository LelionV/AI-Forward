"""Register this site's C2B confirmation/validation URLs with Safaricom.

    python manage.py mpesa_register_urls                         # uses the site address from M-PESA settings
    python manage.py mpesa_register_urls --base-url https://abc.trycloudflare.com
    python manage.py mpesa_register_urls --dry-run               # just print the URLs

In production this is a one-time call per shortcode. To change the URLs later,
delete them under URL Management on the Daraja portal, then run this again.
"""
from django.core.management.base import BaseCommand, CommandError

from payments import daraja
from payments.conf import get_config
from payments.models import MpesaConfig


class Command(BaseCommand):
    help = "Register C2B confirmation and validation URLs with Safaricom Daraja."

    def add_arguments(self, parser):
        parser.add_argument("--base-url", help="Public HTTPS address of this site (overrides the saved site address).")
        parser.add_argument("--response-type", choices=["Completed", "Cancelled"],
                            help="What M-PESA does if the validation URL can't be reached.")
        parser.add_argument("--dry-run", action="store_true", help="Print the URLs without calling Daraja.")

    def handle(self, *args, **opts):
        try:
            confirmation, validation = daraja.callback_urls(opts.get("base_url"))
            for url in (confirmation, validation):
                daraja.check_callback_url(url)
        except daraja.DarajaError as exc:
            raise CommandError(str(exc))

        cfg = get_config()
        self.stdout.write(f"Environment:      {cfg['ENVIRONMENT']}\nShortcode:        {cfg['SHORTCODE'] or '(not set)'}")
        self.stdout.write(f"Confirmation URL: {confirmation}\nValidation URL:   {validation}")
        if opts["dry_run"]:
            self.stdout.write(self.style.WARNING("Dry run: nothing sent to Daraja."))
            return
        try:
            result = daraja.register_c2b_urls(confirmation, validation, opts.get("response_type"))
        except daraja.DarajaError as exc:
            raise CommandError(str(exc))
        MpesaConfig.load().record_registration(confirmation, validation, result)
        self.stdout.write(self.style.SUCCESS(f"Daraja response: {result}"))
