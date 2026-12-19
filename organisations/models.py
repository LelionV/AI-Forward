from django.conf import settings
from django.db import models
from django.utils import timezone


class Organisation(models.Model):
    class Industry(models.TextChoices):
        FINANCE = "finance", "Financial Services / SACCO"
        EDUCATION = "education", "Education / University / School"
        HEALTH = "health", "Healthcare & NGO"
        RETAIL = "retail", "Retail, Logistics & SME"
        TECH = "tech", "Technology & Media"
        PUBLIC = "public", "Public Sector / Institution"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    name = models.CharField(max_length=200)
    industry = models.CharField(max_length=20, choices=Industry.choices, default=Industry.FINANCE)
    country = models.CharField(max_length=80, default="Kenya")
    phone = models.CharField(max_length=30, blank=True)
    coordinator = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="coordinated_organisation"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    review_note = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def is_approved(self):
        return self.status == self.Status.APPROVED

    def set_status(self, status, note=""):
        self.status = status
        self.review_note = note
        self.reviewed_at = timezone.now()
        self.save(update_fields=["status", "review_note", "reviewed_at"])


class EmployeeProfile(models.Model):
    """Links an employee user to the organisation that enrolled them."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="employee_profile")
    organisation = models.ForeignKey(Organisation, on_delete=models.CASCADE, related_name="employees")
    department = models.CharField(max_length=120, blank=True)
    job_title = models.CharField(max_length=120, blank=True)
    staff_number = models.CharField(max_length=60, blank=True)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["user__full_name"]

    def __str__(self):
        return f"{self.user.full_name} ({self.organisation})"
