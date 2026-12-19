import re

from django.conf import settings
from django.db import models
from django.db.models import Sum
from django.urls import reverse
from django.utils.text import slugify


class ServiceCategory(models.Model):
    """Groups services, e.g. 'Training Levels' or 'Corporate Packages'."""

    class Placement(models.TextChoices):
        PROGRAMMES = "programmes", "Programmes page (open to student enrolment)"
        CORPORATE = "corporate", "Corporate page (organisation packages)"
        HIDDEN = "hidden", "Not listed publicly"

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=110, unique=True, blank=True)
    description = models.TextField(blank=True)
    placement = models.CharField(max_length=20, choices=Placement.choices, default=Placement.PROGRAMMES)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "name"]
        verbose_name_plural = "service categories"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class ServiceQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True, category__is_active=True)

    def on_programmes_page(self):
        return self.active().filter(category__placement=ServiceCategory.Placement.PROGRAMMES)

    def on_corporate_page(self):
        return self.active().filter(category__placement=ServiceCategory.Placement.CORPORATE)


class Service(models.Model):
    """A training programme or other service offered to learners."""

    category = models.ForeignKey(ServiceCategory, on_delete=models.PROTECT, related_name="services")
    code = models.CharField(max_length=20, unique=True, help_text="Short code, e.g. LVL-1.")
    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True, blank=True)
    subtitle = models.CharField(max_length=200, blank=True)
    short_description = models.CharField(max_length=255, blank=True, help_text="One line for cards and footers.")
    description = models.TextField(blank=True)
    audience = models.CharField(max_length=255, blank=True)

    fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    duration_weeks = models.PositiveSmallIntegerField(null=True, blank=True)
    duration_label = models.CharField(
        max_length=60, blank=True, help_text="Overrides weeks, e.g. 'Half-day or full-day'."
    )
    capacity = models.PositiveIntegerField(null=True, blank=True, help_text="Maximum active learners. Blank = unlimited.")

    delivery_online = models.BooleanField("Online", default=True)
    delivery_physical = models.BooleanField("Physical", default=True)
    delivery_corporate = models.BooleanField("Corporate", default=True)

    image = models.ImageField(upload_to="services/", blank=True)

    is_active = models.BooleanField(default=True, help_text="Inactive services are hidden and closed to enrolment.")
    is_featured = models.BooleanField(default=False)
    accepts_enrolment = models.BooleanField(default=True, help_text="Untick to show the service without an Enrol button.")
    auto_approve_enrolment = models.BooleanField(
        default=False, help_text="Approved students are activated immediately instead of waiting for admin review."
    )
    order = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ServiceQuerySet.as_manager()

    class Meta:
        ordering = ["category__order", "order", "title"]

    def __str__(self):
        return f"{self.code} · {self.title}"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(f"{self.code}-{self.title}")[:170] or "service"
            slug, n = base, 2
            while Service.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("services:detail", args=[self.slug])

    # Display helpers -------------------------------------------------------
    @property
    def short_label(self):
        """'LEVEL 1: AI FOUNDATIONS' -> 'Level 1'; otherwise the service code."""
        match = re.match(r"\s*(level\s+\d+)", self.title, re.IGNORECASE)
        return match.group(1).title() if match else self.code

    @property
    def currency(self):
        return settings.CURRENCY

    @property
    def duration_display(self):
        if self.duration_label:
            return self.duration_label
        if self.duration_weeks:
            return f"{self.duration_weeks} Week{'s' if self.duration_weeks != 1 else ''}"
        return "Flexible"

    @property
    def delivery_modes(self):
        modes = []
        if self.delivery_online:
            modes.append(("online", "Online"))
        if self.delivery_physical:
            modes.append(("physical", "Physical"))
        if self.delivery_corporate:
            modes.append(("corporate", "Corporate"))
        return modes

    @property
    def delivery_display(self):
        labels = [label for _, label in self.delivery_modes]
        if len(labels) > 1:
            return ", ".join(labels[:-1]) + " & " + labels[-1]
        return labels[0] if labels else "By arrangement"

    @property
    def total_hours(self):
        return self.units.aggregate(total=Sum("hours"))["total"] or 0

    @property
    def unit_count(self):
        return self.units.count()

    def active_learner_count(self):
        return self.enrollments.filter(status__in=["active", "pending"]).count()

    @property
    def is_full(self):
        return self.capacity is not None and self.active_learner_count() >= self.capacity

    @property
    def is_open(self):
        return self.is_active and self.accepts_enrolment and not self.is_full


class Unit(models.Model):
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name="units")
    order = models.PositiveSmallIntegerField(default=1)
    title = models.CharField(max_length=160)
    hours = models.PositiveSmallIntegerField(default=1)
    summary = models.TextField(help_text="Shown publicly on the Programmes page.")
    learning_outcomes = models.TextField(blank=True)
    content = models.TextField(blank=True, help_text="Study notes visible only to enrolled, active learners.")
    resource_url = models.URLField(blank=True, help_text="Optional link to slides, video or reading material.")

    class Meta:
        ordering = ["service", "order"]
        unique_together = [("service", "order")]

    def __str__(self):
        return f"{self.order:02d}. {self.title}"
