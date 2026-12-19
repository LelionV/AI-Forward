import json
from decimal import Decimal
from io import BytesIO, StringIO
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import StudentProfile, User
from learning.models import Enrollment
from services.models import Service

from . import daraja, services
from .models import MpesaConfig, MpesaTransaction

TOKEN = "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6"
DEFAULTS = dict(
    is_active=True, environment="sandbox", consumer_key="key", consumer_secret="secret", shortcode="600984",
    api_version="v2", response_type="Completed", callback_token=TOKEN, callback_base_url="https://aiforwardafrica.com",
    validate_account=False, allowed_ips="", trust_x_forwarded_for=False, timeout=5,
)


def configure(**changes):
    """Save M-PESA settings the way the web form does (single row, cache cleared on save)."""
    obj = MpesaConfig.objects.filter(pk=1).first() or MpesaConfig()
    for key, value in {**DEFAULTS, **changes}.items():
        setattr(obj, key, value)
    obj.save()
    return obj


def payload(trans_id="SLK4H7XQ2P", amount="3500.00", account="AFA-2026-0001", **extra):
    data = {
        "TransactionType": "Pay Bill", "TransID": trans_id, "TransTime": "20261219101530", "TransAmount": amount,
        "BusinessShortCode": "600984", "BillRefNumber": account, "InvoiceNumber": "", "OrgAccountBalance": "49197.00",
        "ThirdPartyTransID": "", "MSISDN": "2547 ***** 149", "FirstName": "Amina", "MiddleName": "", "LastName": "Kamau",
    }
    data.update(extra)
    return data


@override_settings(STUDENT_ID_PREFIX="AFA", MPESA_ENV_OVERRIDES={})
class C2BCallbackTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_site", verbosity=0)
        cls.lvl1 = Service.objects.get(code="LVL-1")   # KES 3,500
        cls.lvl2 = Service.objects.get(code="LVL-2")   # KES 5,000
        cls.admin = User.objects.create_superuser(email="admin@example.com", password="x", full_name="Admin")

    def setUp(self):
        cache.clear()
        configure()
        self.user = User.objects.create_user(email="amina@example.com", password="x", full_name="Amina Kamau")
        self.profile = StudentProfile.objects.create(user=self.user, status="approved")
        self.profile.student_id = "AFA-2026-0001"
        self.profile.save(update_fields=["student_id"])
        self.enrollment = Enrollment.objects.create(student=self.user, service=self.lvl1, amount_due=self.lvl1.fee,
                                                    status="active")
        mail.outbox.clear()

    def confirm(self, data, token=TOKEN, **headers):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse("payments:c2b_confirmation", args=[token]), json.dumps(data),
                                    content_type="application/json", **headers)

    def test_full_payment_confirms_enrolment_and_emails_student(self):
        response = self.confirm(payload())
        self.assertEqual(response.json(), {"ResultCode": "0", "ResultDesc": "Accepted"})
        self.enrollment.refresh_from_db()
        self.assertEqual(self.enrollment.payment_status, "confirmed")
        self.assertEqual(self.enrollment.amount_paid, Decimal("3500.00"))
        self.assertEqual(self.enrollment.payment_reference, "SLK4H7XQ2P")
        tx = MpesaTransaction.objects.get()
        self.assertEqual((tx.status, tx.enrollment, tx.payer_name), ("matched", self.enrollment, "Amina Kamau"))
        self.assertEqual(tx.trans_time.year, 2026)
        self.assertIsNone(tx.applied_by)
        self.assertTrue(any("Payment confirmed" in m.subject and m.to == ["amina@example.com"] for m in mail.outbox))

    def test_account_number_is_forgiving(self):
        for ref in ("afa20260001", " AFA 2026 0001 ", "Afa-2026-0001"):
            self.assertEqual(services.parse_account(ref), ("AFA-2026-0001", None))
        self.assertEqual(services.parse_account("AFA-2026-0001-LVL2"), ("AFA-2026-0001", "LVL2"))
        self.assertEqual(services.parse_account("0712345678"), (None, None))
        self.confirm(payload(account="afa20260001"))
        self.enrollment.refresh_from_db()
        self.assertEqual(self.enrollment.payment_status, "confirmed")

    def test_programme_code_targets_specific_enrolment(self):
        second = Enrollment.objects.create(student=self.user, service=self.lvl2, amount_due=self.lvl2.fee)
        self.confirm(payload(amount="5000", account="AFA-2026-0001-LVL2"))
        second.refresh_from_db(); self.enrollment.refresh_from_db()
        self.assertEqual((second.payment_status, self.enrollment.payment_status), ("confirmed", "unpaid"))

    def test_amount_picks_matching_enrolment(self):
        second = Enrollment.objects.create(student=self.user, service=self.lvl2, amount_due=self.lvl2.fee)
        self.confirm(payload(amount="5000"))
        second.refresh_from_db()
        self.assertEqual(second.payment_status, "confirmed")

    def test_part_payments_accumulate(self):
        self.confirm(payload(trans_id="AAA1111111", amount="1500"))
        self.enrollment.refresh_from_db()
        self.assertEqual((self.enrollment.payment_status, self.enrollment.balance_due), ("partial", Decimal("2000.00")))
        self.assertTrue(any("Part payment" in m.subject for m in mail.outbox))
        self.confirm(payload(trans_id="BBB2222222", amount="2000"))
        self.enrollment.refresh_from_db()
        self.assertEqual((self.enrollment.payment_status, self.enrollment.amount_paid), ("confirmed", Decimal("3500.00")))
        self.assertEqual(list(MpesaTransaction.objects.order_by("received_at").values_list("status", flat=True)),
                         ["partial", "matched"])

    def test_overpayment_is_flagged(self):
        self.confirm(payload(amount="4000"))
        tx = MpesaTransaction.objects.get()
        self.assertEqual(tx.status, "overpaid")
        self.assertIn("500.00", tx.note)

    def test_duplicate_callback_is_idempotent(self):
        self.confirm(payload())
        self.confirm(payload())
        self.assertEqual(MpesaTransaction.objects.count(), 1)
        self.enrollment.refresh_from_db()
        self.assertEqual(self.enrollment.amount_paid, Decimal("3500.00"))

    def test_wrong_token_and_bad_json_rejected(self):
        self.assertEqual(self.confirm(payload(), token="wrong").status_code, 403)
        response = self.client.post(reverse("payments:c2b_confirmation", args=[TOKEN]), "not json",
                                    content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.get(reverse("payments:c2b_confirmation", args=[TOKEN])).status_code, 405)
        self.assertFalse(MpesaTransaction.objects.exists())

    def test_ip_allow_list(self):
        configure(allowed_ips="196.201.214.200\n196.201.214.206")
        self.assertEqual(self.confirm(payload(), REMOTE_ADDR="10.0.0.1").status_code, 403)
        self.assertEqual(self.confirm(payload(), REMOTE_ADDR="196.201.214.200").status_code, 200)
        configure(allowed_ips="196.201.214.200, 196.201.214.206", trust_x_forwarded_for=True)
        ok = self.confirm(payload(trans_id="XFF0000001"), REMOTE_ADDR="127.0.0.1",
                          HTTP_X_FORWARDED_FOR="196.201.214.206, 10.0.0.2")
        self.assertEqual(ok.status_code, 200)

    def test_unmatched_payment_then_admin_assigns(self):
        self.confirm(payload(account="WRONG123"))
        tx = MpesaTransaction.objects.get()
        self.assertEqual(tx.status, "unmatched")
        self.assertTrue(any("needs review" in m.subject for m in mail.outbox))
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("portal:mpesa") + "?status=unmatched"), "WRONG123")
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("portal:mpesa_action", args=[tx.pk]), {"action": "assign", "account": "AFA-2026-0001"})
        tx.refresh_from_db(); self.enrollment.refresh_from_db()
        self.assertEqual((tx.status, tx.applied_by), ("matched", self.admin))
        self.assertEqual(self.enrollment.payment_status, "confirmed")

    def test_admin_ignore_and_reopen(self):
        self.confirm(payload(account="RENT-JULY"))
        tx = MpesaTransaction.objects.get()
        self.client.force_login(self.admin)
        self.client.post(reverse("portal:mpesa_action", args=[tx.pk]), {"action": "ignore"})
        tx.refresh_from_db(); self.assertEqual(tx.status, "ignored")
        self.client.post(reverse("portal:mpesa_action", args=[tx.pk]), {"action": "reopen"})
        tx.refresh_from_db(); self.assertEqual(tx.status, "unmatched")

    def test_student_entering_receipt_applies_waiting_payment(self):
        self.confirm(payload(trans_id="QWE1234567", account="typo"))
        self.client.force_login(self.user)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("learning:submit_payment", args=[self.enrollment.pk]),
                             {"payment_reference": "qwe1234567", "payment_phone": ""})
        self.enrollment.refresh_from_db()
        self.assertEqual(self.enrollment.payment_status, "confirmed")
        self.assertEqual(MpesaTransaction.objects.get().status, "matched")

    def test_receipt_already_used_elsewhere_is_refused(self):
        other_user = User.objects.create_user(email="o@example.com", password="x", full_name="Other")
        StudentProfile.objects.create(user=other_user, status="approved")
        other = Enrollment.objects.create(student=other_user, service=self.lvl1, amount_due=self.lvl1.fee)
        self.confirm(payload())  # applied to Amina
        self.client.force_login(other_user)
        self.client.post(reverse("learning:submit_payment", args=[other.pk]), {"payment_reference": "SLK4H7XQ2P"})
        other.refresh_from_db()
        self.assertEqual(other.payment_status, "unpaid")

    def test_applied_receipt_cannot_be_resubmitted(self):
        self.confirm(payload(trans_id="PART000002", amount="1000"))
        self.client.force_login(self.user)
        page = self.client.get(self.enrollment.get_absolute_url())
        self.assertNotContains(page, 'value="PART000002"')
        self.client.post(reverse("learning:submit_payment", args=[self.enrollment.pk]), {"payment_reference": "PART000002"})
        self.enrollment.refresh_from_db()
        self.assertEqual(self.enrollment.payment_status, "partial")

    def test_paid_enrolments_are_not_paid_twice(self):
        self.enrollment.confirm_payment(self.admin)
        self.confirm(payload(trans_id="NEW0000001"))
        self.assertEqual(MpesaTransaction.objects.get().status, "unmatched")

    def test_validation_endpoint(self):
        url = reverse("payments:c2b_validation", args=[TOKEN])
        post = lambda data: self.client.post(url, json.dumps(data), content_type="application/json").json()
        self.assertEqual(post(payload(account="nobody"))["ResultCode"], "0")  # checking off: accept all
        configure(validate_account=True)
        self.assertEqual(post(payload(account="nobody"))["ResultCode"], "C2B00012")
        self.assertEqual(post(payload(account="AFA20260001"))["ResultCode"], "0")
        self.assertFalse(MpesaTransaction.objects.exists())  # validation never records a payment

    def test_learner_page_shows_paybill_and_balance(self):
        self.confirm(payload(trans_id="PART000001", amount="1000"))
        self.client.force_login(self.user)
        page = self.client.get(self.enrollment.get_absolute_url())
        self.assertContains(page, "600984")
        self.assertContains(page, "AFA-2026-0001")
        self.assertContains(page, "KES 2,500")          # balance
        self.assertContains(page, "confirmed automatically")


@override_settings(MPESA_ENV_OVERRIDES={})
class DarajaClientTests(TestCase):
    def setUp(self):
        cache.clear()
        configure()

    def fake_urlopen(self, responses, calls):
        class Resp:
            def __init__(self, body): self.body = body
            def read(self): return json.dumps(self.body).encode()
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def _open(req, timeout=None):
            calls.append(req)
            return Resp(responses.pop(0))
        return _open

    def test_token_is_cached_and_register_sends_expected_payload(self):
        calls = []
        responses = [{"access_token": "tok", "expires_in": "3599"},
                     {"OriginatorCoversationID": "1", "ResponseCode": "0", "ResponseDescription": "Success"}]
        with mock.patch("urllib.request.urlopen", self.fake_urlopen(responses, calls)):
            result = daraja.register_c2b_urls()
        self.assertEqual(result["ResponseCode"], "0")
        token_req, register_req = calls
        self.assertTrue(token_req.full_url.startswith("https://sandbox.safaricom.co.ke/oauth/v1/generate"))
        self.assertTrue(token_req.headers["Authorization"].startswith("Basic "))
        self.assertEqual(register_req.full_url, "https://sandbox.safaricom.co.ke/mpesa/c2b/v2/registerurl")
        self.assertEqual(register_req.headers["Authorization"], "Bearer tok")
        body = json.loads(register_req.data)
        self.assertEqual(body["ShortCode"], "600984")
        self.assertEqual(body["ResponseType"], "Completed")
        self.assertEqual(body["ConfirmationURL"], f"https://aiforwardafrica.com/payments/c2b/{TOKEN}/confirmation/")
        self.assertEqual(body["ValidationURL"], f"https://aiforwardafrica.com/payments/c2b/{TOKEN}/validation/")
        self.assertEqual(cache.get(daraja.token_cache_key()), "tok")

    def test_simulate_payload_and_production_guard(self):
        calls = []
        cache.set(daraja.token_cache_key(), "tok")
        with mock.patch("urllib.request.urlopen", self.fake_urlopen([{"ResponseCode": "0"}], calls)):
            daraja.simulate_c2b(3500, "254708374149", "AFA-2026-0001")
        body = json.loads(calls[0].data)
        self.assertEqual(body, {"ShortCode": "600984", "CommandID": "CustomerPayBillOnline", "Amount": 3500,
                                "Msisdn": "254708374149", "BillRefNumber": "AFA-2026-0001"})
        configure(environment="production")
        with self.assertRaises(daraja.DarajaError):
            daraja.simulate_c2b(1, "254708374149", "x")

    def test_forbidden_callback_urls(self):
        for bad in ("https://mpesa.example.com/payments/c2b/x/confirmation/",
                    "https://example.com/payments/c2b/execX/confirmation/",
                    "https://localhost:8000/payments/c2b/x/confirmation/"):
            with self.assertRaises(daraja.DarajaError):
                daraja.check_callback_url(bad)
        with self.assertRaises(daraja.DarajaError):
            daraja.check_callback_url("http://example.com/payments/c2b/x/confirmation/", environment="production")
        daraja.check_callback_url("https://aiforwardafrica.com/payments/c2b/abc123/confirmation/")

    def test_http_error_becomes_daraja_error(self):
        import urllib.error

        def boom(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 400, "Bad", {}, BytesIO(b'{"errorMessage":"Invalid"}'))
        with mock.patch("urllib.request.urlopen", boom):
            with self.assertRaises(daraja.DarajaError):
                daraja.get_access_token()

    def test_register_command_dry_run(self):
        out = StringIO()
        call_command("mpesa_register_urls", "--dry-run", "--base-url", "https://abc.example.org", stdout=out)
        self.assertIn(f"https://abc.example.org/payments/c2b/{TOKEN}/confirmation/", out.getvalue())


@override_settings(MPESA_ENV_OVERRIDES={})
class WebSettingsTests(TestCase):
    """The M-PESA configuration is managed from Management portal -> M-PESA -> Settings."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_site", verbosity=0)
        cls.owner = User.objects.create_superuser(email="owner@example.com", password="x", full_name="Owner")
        cls.staff = User.objects.create_user(email="staff@example.com", password="x", full_name="Staff", is_staff=True)

    def setUp(self):
        cache.clear()
        self.client.force_login(self.owner)
        self.url = reverse("portal:mpesa_settings")

    def form_data(self, **changes):
        data = {
            "environment": "sandbox", "consumer_key": "ck_live", "consumer_secret": "cs_live", "shortcode": "600984",
            "api_version": "v2", "response_type": "Completed", "callback_base_url": "https://aiforwardafrica.com/",
            "allowed_ips": "", "timeout": "30",
        }
        data.update(changes)
        return {k: v for k, v in data.items() if v is not None}

    def test_defaults_and_auto_generated_token(self):
        page = self.client.get(self.url)
        self.assertEqual(page.status_code, 200)
        cfg = MpesaConfig.load()
        self.assertEqual(len(cfg.callback_token), 48)
        self.assertFalse(cfg.is_active)
        self.assertContains(page, "Setup checklist")
        self.assertContains(page, "/payments/c2b/")
        self.assertNotContains(page, cfg.callback_token)  # token is shortened on screen

    def test_save_settings_and_secret_is_write_only(self):
        response = self.client.post(self.url, self.form_data(is_active="on"))
        self.assertRedirects(response, self.url)
        cfg = MpesaConfig.objects.get()
        self.assertEqual((cfg.consumer_key, cfg.consumer_secret, cfg.shortcode), ("ck_live", "cs_live", "600984"))
        self.assertEqual(cfg.callback_base_url, "https://aiforwardafrica.com")  # trailing slash removed
        self.assertEqual(cfg.updated_by, self.owner)
        self.assertNotContains(self.client.get(self.url), "cs_live")
        # Blank secret keeps the saved one
        self.client.post(self.url, self.form_data(consumer_secret="", shortcode="174379", is_active="on"))
        cfg.refresh_from_db()
        self.assertEqual((cfg.consumer_secret, cfg.shortcode), ("cs_live", "174379"))
        from .conf import get_config
        self.assertTrue(get_config()["ENABLED"])

    def test_validation_errors(self):
        r = self.client.post(self.url, self.form_data(consumer_key="", is_active="on"))
        self.assertContains(r, "before switching automatic confirmation on")
        r = self.client.post(self.url, self.form_data(shortcode="60-0984"))
        self.assertContains(r, "digits only")
        r = self.client.post(self.url, self.form_data(allowed_ips="196.201.214.200\nnot-an-ip"))
        self.assertContains(r, "not-an-ip")
        r = self.client.post(self.url, self.form_data(callback_base_url="https://pay.safaricom-partner.co.ke"))
        self.assertContains(r, "Daraja rejects callback URLs")
        r = self.client.post(self.url, self.form_data(environment="production", callback_base_url="http://aiforwardafrica.com"))
        self.assertContains(r, "must use HTTPS")
        self.assertFalse(MpesaConfig.objects.filter(consumer_key="ck_live").exists())

    def test_only_superusers(self):
        self.client.force_login(self.staff)
        self.assertRedirects(self.client.get(self.url), reverse("portal:overview"))
        self.client.post(reverse("portal:mpesa_settings_action"), {"action": "regenerate_token"})
        self.assertEqual(self.client.get(reverse("portal:mpesa")).status_code, 200)  # staff still see payments

    def test_env_variable_overrides_and_locks_field(self):
        configure(shortcode="600984")
        with self.settings(MPESA_ENV_OVERRIDES={"SHORTCODE": "777777", "CONSUMER_SECRET": "from-env"}):
            from .conf import get_config
            cfg = get_config()
            self.assertEqual((cfg["SHORTCODE"], cfg["CONSUMER_SECRET"]), ("777777", "from-env"))
            self.assertEqual(cfg["LOCKED"], {"SHORTCODE", "CONSUMER_SECRET"})
            page = self.client.get(self.url)
            self.assertContains(page, "Set on the server by MPESA_SHORTCODE (777777)")
            self.assertContains(page, "MPESA_CONSUMER_SECRET (hidden)")
            self.assertNotContains(page, "from-env")
            self.client.post(self.url, self.form_data(shortcode="111111", is_active="on"))
            self.assertEqual(MpesaConfig.objects.get().shortcode, "600984")  # locked field not overwritten

    def test_regenerate_token(self):
        old = configure().callback_token
        self.client.post(reverse("portal:mpesa_settings_action"), {"action": "regenerate_token"})
        new = MpesaConfig.objects.get().callback_token
        self.assertNotEqual(old, new)
        self.assertEqual(self.client.post(reverse("payments:c2b_confirmation", args=[old]), "{}",
                                          content_type="application/json").status_code, 403)

    def test_test_connection_and_register_record_status(self):
        configure(is_active=True)
        with mock.patch.object(daraja, "get_access_token", return_value="tok"):
            self.client.post(reverse("portal:mpesa_settings_action"), {"action": "test"})
        cfg = MpesaConfig.objects.get()
        self.assertTrue(cfg.last_check_ok)
        with mock.patch.object(daraja, "get_access_token", side_effect=daraja.DarajaError("Invalid credentials")):
            self.client.post(reverse("portal:mpesa_settings_action"), {"action": "test"})
        cfg.refresh_from_db()
        self.assertFalse(cfg.last_check_ok)
        self.assertIn("Invalid credentials", cfg.last_check_message)

        with mock.patch.object(daraja, "register_c2b_urls", return_value={"ResponseCode": "0", "ResponseDescription": "Success"}) as reg:
            response = self.client.post(reverse("portal:mpesa_settings_action"), {"action": "register"}, follow=True)
        confirmation_url, validation_url = reg.call_args.args
        self.assertEqual(confirmation_url, f"https://aiforwardafrica.com/payments/c2b/{TOKEN}/confirmation/")
        cfg.refresh_from_db()
        self.assertEqual((cfg.registered_confirmation_url, cfg.registered_validation_url), (confirmation_url, validation_url))
        self.assertContains(response, "URLs registered with Safaricom")
        self.assertContains(response, "Registered ")  # checklist step done

    def test_simulate_action(self):
        configure()
        with mock.patch.object(daraja, "simulate_c2b", return_value={"ResponseDescription": "Accept the service request successfully."}) as sim:
            self.client.post(reverse("portal:mpesa_settings_action"),
                             {"action": "simulate", "account": "AFA-2026-0001", "amount": "50", "phone": "254708374149"})
        sim.assert_called_once_with(50, "254708374149", "AFA-2026-0001")

    def test_switched_off_records_but_does_not_apply(self):
        configure(is_active=False)
        user = User.objects.create_user(email="s@example.com", password="x", full_name="S")
        profile = StudentProfile.objects.create(user=user, status="approved")
        lvl1 = Service.objects.get(code="LVL-1")
        e = Enrollment.objects.create(student=user, service=lvl1, amount_due=lvl1.fee, status="active")
        self.client.post(reverse("payments:c2b_confirmation", args=[TOKEN]),
                         json.dumps(payload(account=profile.student_id)), content_type="application/json")
        tx = MpesaTransaction.objects.get()
        self.assertEqual(tx.status, "received")
        e.refresh_from_db()
        self.assertEqual(e.payment_status, "unpaid")
        page = self.client.get(reverse("portal:mpesa"))
        self.assertContains(page, "Automatic confirmation is off")
        # Students aren't told payments are automatic while it's off
        self.client.force_login(user)
        self.assertNotContains(self.client.get(e.get_absolute_url()), "confirmed automatically")
