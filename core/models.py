from django.core.cache import cache
from django.db import models


class SiteSettings(models.Model):
    """Single row holding the editable branding and contact details."""

    CACHE_KEY = "site_settings"

    # Branding
    site_name = models.CharField(max_length=120, default="AI Forward Africa")
    tagline = models.CharField(max_length=160, default="Learn AI. Build Africa.")
    short_description = models.TextField(
        default="Accessible, affordable, and practical artificial intelligence education for African "
        "students, working professionals, and institutions."
    )

    # Home page hero
    hero_eyebrow = models.CharField(max_length=160, default="AI Forward Africa · Nairobi & Pan-African Online Delivery")
    hero_title = models.CharField(max_length=200, default="Learn AI. Build Africa. Practical Training for Every Career.")
    hero_subtitle = models.TextField(
        default="Accessible, affordable artificial intelligence education built for African university "
        "students, secondary school graduates, working professionals, and forward-looking organisations."
    )
    hero_image = models.ImageField(upload_to="site/", blank=True)
    about_image = models.ImageField(upload_to="site/", blank=True)

    # About
    about_intro = models.TextField(
        default="AI Forward Africa is an African AI education and training company dedicated to closing the "
        "practical AI skills gap for students, professionals, and enterprises."
    )
    mission = models.TextField(
        default="To make artificial intelligence education accessible, affordable and practical for African "
        "students, employees and organisations."
    )
    vision = models.TextField(
        default="To become a recognised African AI education brand empowering learners and institutions from "
        "secondary school through executive leadership."
    )

    # Contact
    contact_email = models.EmailField(default="sironkasakimba@gmail.com")
    contact_phone = models.CharField(max_length=40, blank=True)
    website = models.CharField(max_length=120, default="aiforwardafrica.com")
    location = models.CharField(max_length=160, default="Nairobi, Kenya · Pan-African Online Campus")

    # Payments
    mpesa_paybill = models.CharField("M-PESA Paybill / Till", max_length=20, blank=True)
    mpesa_account_hint = models.CharField(
        "M-PESA account instructions", max_length=160, default="Use your Student ID as the account number."
    )

    # Platform behaviour
    registration_open = models.BooleanField(default=True)
    auto_approve_students = models.BooleanField(
        default=False, help_text="Skip manual review and approve new student accounts immediately."
    )

    # Legal pages
    privacy_policy = models.TextField(blank=True)
    terms_and_conditions = models.TextField(blank=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "site settings"
        verbose_name_plural = "site settings"

    def __str__(self):
        return "Site settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(self.CACHE_KEY)

    def delete(self, *args, **kwargs):
        pass  # The settings row is never deleted.

    @classmethod
    def load(cls):
        obj = cache.get(cls.CACHE_KEY)
        if obj is None:
            obj, _ = cls.objects.get_or_create(pk=1)
            cache.set(cls.CACHE_KEY, obj, 300)
        return obj


class FAQ(models.Model):
    question = models.CharField(max_length=255)
    answer = models.TextField()
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "FAQ"
        verbose_name_plural = "FAQs"

    def __str__(self):
        return self.question


class Announcement(models.Model):
    class Audience(models.TextChoices):
        ALL = "all", "All learners"
        STUDENTS = "students", "Individual students"
        EMPLOYEES = "employees", "Corporate employees"

    title = models.CharField(max_length=200)
    body = models.TextField()
    audience = models.CharField(max_length=20, choices=Audience.choices, default=Audience.ALL)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class ContactMessage(models.Model):
    name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=30, blank=True)
    subject = models.CharField(max_length=200)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.subject} — {self.name}"


class CorporateInquiry(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "New"
        CONTACTED = "contacted", "Contacted"
        WON = "won", "Converted"
        CLOSED = "closed", "Closed"

    full_name = models.CharField(max_length=150)
    organisation = models.CharField(max_length=200)
    email = models.EmailField()
    phone = models.CharField(max_length=30)
    scope = models.TextField("Training scope & team size")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "corporate inquiries"

    def __str__(self):
        return f"{self.organisation} — {self.full_name}"


class LeadershipMember(models.Model):
    """A person shown under Leadership. The role is free text, so any title works."""

    name = models.CharField(max_length=120)
    role = models.CharField(max_length=120, help_text="Type any title, e.g. COO or Head of Training.")
    bio = models.TextField(blank=True)
    photo = models.ImageField(upload_to="leadership/", blank=True, help_text="A square photo works best.")
    contact = models.CharField("Contact line", max_length=160, blank=True, help_text="Shown below the bio.")
    order = models.PositiveIntegerField(default=0, help_text="Lower numbers appear first.")
    is_active = models.BooleanField("Show on website", default=True)
    show_in_footer = models.BooleanField(default=False)
    signs_certificates = models.BooleanField(
        default=False, help_text="Name and role appear on certificates. If several are ticked, the first is used."
    )

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.name

    @property
    def initials(self):
        return "".join(word[0] for word in self.name.split()[:2]).upper()


class NotificationConfig(models.Model):
    """Email server and notification switches edited in the management portal (single row)."""

    class Security(models.TextChoices):
        TLS = "tls", "STARTTLS (usually port 587)"
        SSL = "ssl", "SSL (usually port 465)"
        NONE = "none", "None (testing only)"

    smtp_host = models.CharField(
        "SMTP server", max_length=200, blank=True,
        help_text="e.g. smtp.gmail.com. Leave blank to use the server's own email settings.",
    )
    smtp_port = models.PositiveIntegerField("Port", default=587)
    security = models.CharField(max_length=4, choices=Security.choices, default=Security.TLS)
    username = models.CharField(max_length=200, blank=True)
    password = models.CharField(max_length=200, blank=True)
    from_name = models.CharField("Sender name", max_length=120, blank=True)
    from_email = models.EmailField("Sender email", blank=True)
    admin_emails = models.TextField(
        "Admin recipients", blank=True,
        help_text="One or more addresses, separated by commas or new lines. Blank uses the site contact email.",
    )

    registered_student = models.BooleanField("Email the student", default=True)
    registered_admin = models.BooleanField("Email the admins", default=True)
    accepted_student = models.BooleanField("Email the student", default=True)
    accepted_admin = models.BooleanField("Email the admins", default=True)
    rejected_student = models.BooleanField("Email the student", default=True)
    rejected_admin = models.BooleanField("Email the admins", default=True)

    class Meta:
        verbose_name = verbose_name_plural = "email settings"

    def __str__(self):
        return "Email settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]
