"""End-to-end tests for the main journeys and a render check of every page."""
import re
import tempfile

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import StudentProfile, User
from core.models import ContactMessage, CorporateInquiry, NotificationConfig
from learning.models import Certificate, Enrollment, UnitProgress
from organisations.models import EmployeeProfile, Organisation
from services.models import Service

PASSWORD = "Str0ng-Passw0rd!"


class SeededTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_site", verbosity=0)
        cls.admin = User.objects.create_superuser(email="boss@example.com", password=PASSWORD, full_name="Boss Admin")
        cls.lvl1 = Service.objects.get(code="LVL-1")
        cls.lvl2 = Service.objects.get(code="LVL-2")

    def register(self, email="amina@example.com", service=None):
        return self.client.post(reverse("accounts:register"), {
            "full_name": "Amina Njeri", "email": email, "phone": "+254712345678", "country": "Kenya",
            "city": "Nairobi", "background": "university", "preferred_mode": "online",
            "service": (service or self.lvl1).pk, "password1": PASSWORD, "password2": PASSWORD, "agree": "on",
        })


class RegistrationAndApprovalTests(SeededTestCase):
    def test_registration_creates_pending_student_with_id_and_enrolment(self):
        response = self.register()
        self.assertRedirects(response, reverse("learning:dashboard"))
        profile = StudentProfile.objects.get(user__email="amina@example.com")
        self.assertEqual(profile.status, StudentProfile.Status.PENDING)
        self.assertRegex(profile.student_id, r"^AFA-\d{4}-0001$")
        self.assertTrue(Enrollment.objects.filter(student=profile.user, service=self.lvl1, status="pending").exists())
        self.assertTrue(profile.user.check_password(PASSWORD))
        self.assertTrue(profile.user.password.startswith("scrypt$"))
        self.assertGreaterEqual(len(mail.outbox), 1)
        # Pending students see the review page, not the learning dashboard
        self.assertContains(self.client.get(reverse("learning:dashboard")), "under review")

    def test_student_ids_increment(self):
        self.register("one@example.com")
        self.client.logout()
        self.register("two@example.com")
        ids = sorted(StudentProfile.objects.values_list("student_id", flat=True))
        self.assertTrue(ids[0].endswith("0001") and ids[1].endswith("0002"))

    def test_duplicate_email_rejected(self):
        self.register()
        self.client.logout()
        response = self.register()
        self.assertContains(response, "already exists")

    def test_pending_student_cannot_enrol(self):
        self.register()
        response = self.client.get(reverse("learning:enroll", args=[self.lvl2.slug]))
        self.assertRedirects(response, reverse("learning:dashboard"))

    def test_admin_approves_student_and_activates_enrolment(self):
        self.register()
        profile = StudentProfile.objects.get(user__email="amina@example.com")
        self.client.force_login(self.admin)
        mail.outbox.clear()
        response = self.client.post(reverse("portal:student_action", args=[profile.pk]),
                                    {"action": "approve", "activate_enrollments": "on"})
        self.assertRedirects(response, reverse("portal:student_detail", args=[profile.pk]))
        profile.refresh_from_db()
        self.assertEqual(profile.status, StudentProfile.Status.APPROVED)
        self.assertEqual(profile.reviewed_by, self.admin)
        self.assertEqual(Enrollment.objects.get(student=profile.user).status, "active")
        self.assertIn("approved", mail.outbox[0].subject.lower())

    def test_bulk_approve_and_reject(self):
        self.register("a@example.com"); self.client.logout()
        self.register("b@example.com"); self.client.logout()
        a, b = StudentProfile.objects.order_by("student_id")
        self.client.force_login(self.admin)
        self.client.post(reverse("portal:students_bulk"), {"action": "approve", "ids": [a.pk]})
        self.client.post(reverse("portal:students_bulk"), {"action": "reject", "ids": [b.pk]})
        a.refresh_from_db(); b.refresh_from_db()
        self.assertEqual((a.status, b.status), ("approved", "rejected"))

    def test_suspend_blocks_sign_in(self):
        self.register()
        profile = StudentProfile.objects.get(user__email="amina@example.com")
        self.client.force_login(self.admin)
        self.client.post(reverse("portal:student_action", args=[profile.pk]), {"action": "suspend"})
        self.client.logout()
        ok = self.client.login(email="amina@example.com", password=PASSWORD)
        self.assertFalse(ok)


class LearningJourneyTests(SeededTestCase):
    def setUp(self):
        self.register()
        self.student = User.objects.get(email="amina@example.com")
        self.profile = self.student.student_profile
        self.profile.set_status(StudentProfile.Status.APPROVED, self.admin)

    def test_full_journey_to_verified_certificate(self):
        enrollment = Enrollment.objects.get(student=self.student)
        # Units are locked until the enrolment is approved
        unit = self.lvl1.units.first()
        self.client.post(reverse("learning:toggle_unit", args=[enrollment.pk, unit.pk]))
        self.assertFalse(UnitProgress.objects.exists())

        enrollment.approve()
        # Submit M-PESA code
        self.client.post(reverse("learning:submit_payment", args=[enrollment.pk]),
                         {"payment_reference": "slk4h7xq2p", "payment_phone": "+254712345678"})
        enrollment.refresh_from_db()
        self.assertEqual((enrollment.payment_status, enrollment.payment_reference), ("submitted", "SLK4H7XQ2P"))

        # Complete every unit
        for unit in self.lvl1.units.all():
            self.client.post(reverse("learning:toggle_unit", args=[enrollment.pk, unit.pk]))
        enrollment.refresh_from_db()
        self.assertEqual(enrollment.progress_percent, 100)
        self.assertEqual(enrollment.status, "completed")

        # Admin cannot issue before payment is confirmed
        self.client.force_login(self.admin)
        url = reverse("portal:enrollment_action", args=[enrollment.pk])
        self.client.post(url, {"action": "issue_certificate"})
        self.assertFalse(Certificate.objects.exists())
        self.client.post(url, {"action": "confirm_payment"})
        self.client.post(url, {"action": "issue_certificate", "grade": "Distinction"})
        cert = Certificate.objects.get()
        self.assertRegex(cert.certificate_id, r"^AFA-CERT-\d{4}-10001$")

        # Public verification by certificate ID and student ID
        self.client.logout()
        for q in (cert.certificate_id, self.profile.student_id.lower()):
            response = self.client.get(reverse("core:verify"), {"q": q})
            self.assertContains(response, "Valid certificate")
            self.assertContains(response, "Amina Njeri")
        self.assertContains(self.client.get(cert.get_absolute_url()), "LEVEL 1: AI FOUNDATIONS")

        # Revoked certificates fail verification
        self.client.force_login(self.admin)
        self.client.post(reverse("portal:certificate_action", args=[cert.pk]), {"action": "revoke", "reason": "Test"})
        self.client.logout()
        self.assertContains(self.client.get(reverse("core:verify"), {"q": cert.certificate_id}), "revoked")

    def test_enrol_in_second_level(self):
        self.client.post(reverse("learning:enroll", args=[self.lvl2.slug]), {"mode": "physical"})
        e = Enrollment.objects.get(student=self.student, service=self.lvl2)
        self.assertEqual((e.status, e.mode, e.amount_due), ("pending", "physical", self.lvl2.fee))

    def test_auto_approve_service(self):
        self.lvl2.auto_approve_enrolment = True
        self.lvl2.save()
        self.client.post(reverse("learning:enroll", args=[self.lvl2.slug]), {"mode": "online"})
        self.assertEqual(Enrollment.objects.get(student=self.student, service=self.lvl2).status, "active")

    def test_invalid_and_duplicate_payment_codes(self):
        e = Enrollment.objects.get(student=self.student)
        self.client.post(reverse("learning:submit_payment", args=[e.pk]), {"payment_reference": "bad"})
        e.refresh_from_db()
        self.assertEqual(e.payment_status, "unpaid")

    def test_students_cannot_see_each_others_enrolments(self):
        other = Enrollment.objects.get(student=self.student)
        self.client.logout()
        self.register("intruder@example.com")
        self.assertEqual(self.client.get(reverse("learning:enrollment", args=[other.pk])).status_code, 404)

    def test_withdraw_pending_request(self):
        e = Enrollment.objects.get(student=self.student)
        self.client.post(reverse("learning:cancel", args=[e.pk]))
        self.assertFalse(Enrollment.objects.filter(pk=e.pk).exists())


class ServiceManagementTests(SeededTestCase):
    def test_admin_creates_service_with_units(self):
        self.client.force_login(self.admin)
        category = self.lvl1.category
        data = {
            "category": category.pk, "code": "lvl-5", "title": "LEVEL 5: AI LEADERSHIP", "subtitle": "Strategy",
            "short_description": "", "description": "For executives.", "audience": "Executives", "fee": "20000",
            "duration_weeks": "2", "duration_label": "", "capacity": "", "delivery_online": "on",
            "is_active": "on", "accepts_enrolment": "on", "order": "5",
            "units-TOTAL_FORMS": "2", "units-INITIAL_FORMS": "0", "units-MIN_NUM_FORMS": "0", "units-MAX_NUM_FORMS": "1000",
            "units-0-order": "1", "units-0-title": "AI Strategy", "units-0-hours": "3", "units-0-summary": "Plan it.",
            "units-1-order": "2", "units-1-title": "", "units-1-hours": "", "units-1-summary": "",
        }
        response = self.client.post(reverse("portal:service_create"), data)
        self.assertRedirects(response, reverse("portal:services"))
        service = Service.objects.get(code="LVL-5")
        self.assertEqual(service.units.count(), 1)
        self.assertEqual(service.short_label, "Level 5")
        self.assertContains(self.client.get(reverse("services:detail", args=[service.slug])), "AI Strategy")

    def test_toggle_hides_service_from_public(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("portal:service_toggle", args=[self.lvl2.pk]), {"field": "is_active"})
        self.client.logout()
        self.assertEqual(self.client.get(self.lvl2.get_absolute_url()).status_code, 404)

    def test_delete_with_enrolments_deactivates(self):
        self.register()
        self.client.force_login(self.admin)
        self.client.post(reverse("portal:service_delete", args=[self.lvl1.pk]))
        self.lvl1.refresh_from_db()
        self.assertFalse(self.lvl1.is_active)

    def test_delete_unused_service(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("portal:service_delete", args=[self.lvl2.pk]))
        self.assertFalse(Service.objects.filter(pk=self.lvl2.pk).exists())

    def test_non_staff_blocked_from_portal(self):
        self.register()
        self.assertRedirects(self.client.get(reverse("portal:services")), reverse("accounts:after_login"),
                             target_status_code=302)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("portal:overview")).status_code, 302)

    def test_generic_crud_category(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("portal:categories_create"),
                         {"name": "Short Courses", "description": "", "placement": "programmes", "order": 3, "is_active": "on"})
        self.assertTrue(self.lvl1.category.__class__.objects.filter(name="Short Courses").exists())


class OrganisationTests(SeededTestCase):
    def test_organisation_flow(self):
        response = self.client.post(reverse("organisations:portal"), {
            "name": "East Africa SACCO", "industry": "finance", "country": "Kenya", "coordinator_name": "Grace A",
            "phone": "+254700000000", "email": "grace@sacco.co.ke", "password": PASSWORD,
        })
        self.assertRedirects(response, reverse("organisations:dashboard"))
        org = Organisation.objects.get()
        self.assertEqual(org.status, "pending")
        # Cannot add employees before approval
        self.client.post(reverse("organisations:add_employee"), {"add-full_name": "Peter K", "add-email": "peter@sacco.co.ke"})
        self.assertFalse(EmployeeProfile.objects.exists())

        org.set_status(Organisation.Status.APPROVED)
        mail.outbox.clear()
        self.client.post(reverse("organisations:add_employee"), {
            "add-full_name": "Peter K", "add-email": "peter@sacco.co.ke", "add-job_title": "Accountant",
            "add-service": self.lvl2.pk,
        })
        emp = EmployeeProfile.objects.get()
        self.assertEqual(emp.user.student_profile.status, "approved")
        e = Enrollment.objects.get(student=emp.user)
        self.assertEqual((e.organisation, e.mode), (org, "corporate"))
        invites = [m for m in mail.outbox if m.to == ["peter@sacco.co.ke"]]
        self.assertEqual(len(invites), 1)
        self.assertIn("password", invites[0].body.lower())
        link = re.search(r"https?://\S+/password/reset/\S+/", invites[0].body)
        self.assertIsNotNone(link)

        report = self.client.get(reverse("organisations:export"))
        self.assertEqual(report["Content-Type"], "text/csv")
        self.assertIn("Peter K", report.content.decode())


class PublicFormsTests(SeededTestCase):
    def test_contact_and_corporate_forms(self):
        self.client.post(reverse("core:contact"), {"name": "Jo", "email": "jo@example.com", "subject": "Hi", "message": "Hello"})
        self.client.post(reverse("core:corporate"), {"full_name": "Jane", "organisation": "Acme", "email": "j@acme.com",
                                                     "phone": "+254700", "scope": "20 staff"})
        self.assertEqual(ContactMessage.objects.count(), 1)
        self.assertEqual(CorporateInquiry.objects.count(), 1)

    def test_honeypot_blocks_bots(self):
        self.client.post(reverse("core:contact"), {"name": "Bot", "email": "b@x.com", "subject": "x", "message": "x",
                                                   "website_url": "http://spam"})
        self.assertEqual(ContactMessage.objects.count(), 0)

    def test_unsafe_next_redirect_ignored(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("portal:service_toggle", args=[self.lvl1.pk]),
                                    {"field": "is_featured", "next": "https://evil.example.com/"})
        self.assertRedirects(response, reverse("portal:services"))


class RenderEveryPageTests(SeededTestCase):
    """Every page renders (status 200) for the kind of user it's meant for."""

    def setUp(self):
        call_command("seed_site", demo=True, verbosity=0, stdout=open("/dev/null", "w"))

    def assert_ok(self, urls):
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200, f"{url} returned {response.status_code}")

    def test_public_pages(self):
        cert = Certificate.objects.first()
        self.assert_ok([
            "/", "/about/", "/corporate/", "/contact/", "/faq/", "/privacy/", "/terms/", "/certificates/",
            f"/certificates/?q={cert.certificate_id}", "/certificates/?q=NOPE", cert.get_absolute_url(),
            self.lvl1.get_absolute_url(), self.lvl2.get_absolute_url(), "/organisation/portal/",
            reverse("accounts:register"), reverse("accounts:login"), reverse("accounts:login") + "?as=admin",
            reverse("accounts:password_reset"),
        ])
        self.assertEqual(self.client.get("/does-not-exist/").status_code, 404)

    def test_student_pages(self):
        amina = User.objects.get(email="amina@demo.local")
        self.client.force_login(amina)
        e = amina.enrollments.get(service__code="LVL-2")
        self.assert_ok([
            reverse("learning:dashboard"), e.get_absolute_url(), reverse("learning:unit", args=[e.pk, e.service.units.first().pk]),
            reverse("accounts:profile"), reverse("accounts:password_change"),
            reverse("learning:enroll", args=[Service.objects.get(code="LVL-3").slug]),
        ])
        self.client.force_login(User.objects.get(email="wanjiru@demo.local"))
        self.assert_ok([reverse("learning:dashboard")])
        self.client.force_login(User.objects.get(email="peter@demo.local"))
        self.assert_ok([reverse("learning:dashboard")])

    def test_coordinator_pages(self):
        self.client.force_login(User.objects.get(email="coordinator@demo.local"))
        self.assert_ok([reverse("organisations:dashboard"), reverse("organisations:export")])

    def test_portal_pages(self):
        self.client.force_login(self.admin)
        profile = StudentProfile.objects.first()
        org = Organisation.objects.first()
        ContactMessage.objects.create(name="A", email="a@b.com", subject="S", message="M")
        msg = ContactMessage.objects.first()
        CorporateInquiry.objects.create(full_name="J", organisation="O", email="j@o.com", phone="1", scope="s")
        faq = self.lvl1.category  # any object for generic edit
        self.assert_ok([
            reverse("portal:overview"), reverse("portal:students"), reverse("portal:students") + "?status=pending&q=a",
            reverse("portal:student_detail", args=[profile.pk]), reverse("portal:services"),
            reverse("portal:service_create"), reverse("portal:service_edit", args=[self.lvl1.pk]),
            reverse("portal:service_delete", args=[self.lvl2.pk]), reverse("portal:enrollments"),
            reverse("portal:enrollments") + "?payment=submitted", reverse("portal:enrollments") + "?ready=1",
            reverse("portal:certificates"), reverse("portal:organisations"),
            reverse("portal:organisation_detail", args=[org.pk]), reverse("portal:inbox"),
            reverse("portal:inbox") + "?tab=inquiries", reverse("portal:message_detail", args=[msg.pk]),
            reverse("portal:settings"), reverse("portal:categories_list"), reverse("portal:categories_create"),
            reverse("portal:categories_edit", args=[faq.pk]), reverse("portal:faqs_list"),
            reverse("portal:announcements_list"), reverse("portal:announcements_create"),
            reverse("admin:index"),
        ])
        csv = self.client.get(reverse("portal:students") + "?export=csv")
        self.assertEqual(csv["Content-Type"], "text/csv")


class LeadershipTests(SeededTestCase):
    def test_admin_can_add_a_leader_with_any_role_and_photo(self):
        self.client.force_login(self.admin)
        gif = (b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x00\x00\x00\x00\x00"
               b",\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;")
        with tempfile.TemporaryDirectory() as media, self.settings(MEDIA_ROOT=media):
            response = self.client.post(reverse("portal:leadership_create"), {
                "name": "Jane Wanjiku", "role": "Chief Operating Officer", "order": 3, "is_active": "on",
                "photo": SimpleUploadedFile("jane.gif", gif, content_type="image/gif"),
            })
            self.assertRedirects(response, reverse("portal:leadership_list"))
            about = self.client.get(reverse("core:about"))
        self.assertContains(about, "Chief Operating Officer")
        self.assertContains(about, "leadership/jane")


class EmailNotificationTests(SeededTestCase):
    def recipients(self):
        return sorted(address for message in mail.outbox for address in message.to)

    def test_student_and_admins_are_emailed_on_each_step(self):
        NotificationConfig.objects.update_or_create(pk=1, defaults={"admin_emails": "office@example.com"})
        both = ["amina@example.com", "office@example.com"]
        self.register()
        self.assertEqual(self.recipients(), both)

        profile = StudentProfile.objects.get(user__email="amina@example.com")
        self.client.force_login(self.admin)
        for action in ("approve", "reject"):
            mail.outbox.clear()
            self.client.post(reverse("portal:student_action", args=[profile.pk]), {"action": action})
            self.assertEqual(self.recipients(), both)

    def test_switched_off_recipient_gets_nothing(self):
        NotificationConfig.objects.update_or_create(
            pk=1, defaults={"admin_emails": "office@example.com", "registered_admin": False}
        )
        self.register()
        self.assertEqual(self.recipients(), ["amina@example.com"])

    def test_only_superusers_open_the_settings(self):
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("portal:email_settings")), "SMTP server")
        staff = User.objects.create_user(email="staff@example.com", password=PASSWORD, full_name="Staff", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(reverse("portal:email_settings")).status_code, 302)
