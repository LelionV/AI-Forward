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
    founder_name = models.CharField(max_length=120, blank=True, default="Sakimba Sironka")
    founder_bio = models.TextField(
        blank=True,
        default="Founder of AI Forward Africa, driving curriculum design, grassroots access for Kenyan and African "
        "students, and institutional partnerships across schools, universities, and businesses.",
    )
    ceo_name = models.CharField(max_length=120, blank=True, default="Novil Dan Omondi")
    ceo_bio = models.TextField(
        blank=True,
        default="Chief Executive Officer leading operational growth, enterprise training delivery, strategic "
        "collaborations, and continental expansion of AI Forward Africa's certification standards.",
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
