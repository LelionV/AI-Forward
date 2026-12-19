"""Sandbox only: make Safaricom send a test C2B payment to your registered URLs.

    python manage.py mpesa_simulate --account AFA-2026-0001 --amount 3500
"""
from django.core.management.base import BaseCommand, CommandError

from payments import daraja


class Command(BaseCommand):
    help = "Simulate a C2B Paybill payment in the Daraja sandbox."

    def add_arguments(self, parser):
        parser.add_argument("--account", required=True, help="Account number the customer types (a Student ID).")
        parser.add_argument("--amount", required=True, type=int)
        parser.add_argument("--phone", default="254708374149", help="Sandbox test MSISDN.")

    def handle(self, *args, **opts):
        try:
            result = daraja.simulate_c2b(opts["amount"], opts["phone"], opts["account"])
        except daraja.DarajaError as exc:
            raise CommandError(str(exc))
        self.stdout.write(self.style.SUCCESS(f"Daraja response: {result}"))
        self.stdout.write("Watch the server log; the confirmation callback should arrive within a few seconds.")
