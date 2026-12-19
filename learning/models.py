from django.conf import settings
from django.db import IntegrityError, models, transaction
from django.urls import reverse
from django.utils import timezone


class Enrollment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        ACTIVE = "active", "Active"
        COMPLETED = "completed", "Completed"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    class PaymentStatus(models.TextChoices):
        UNPAID = "unpaid", "Unpaid"
        SUBMITTED = "submitted", "Awaiting confirmation"
        PARTIAL = "partial", "Part paid"
        CONFIRMED = "confirmed", "Paid"
        WAIVED = "waived", "Waived / Sponsored"

    class Mode(models.TextChoices):
        ONLINE = "online", "Online"
        PHYSICAL = "physical", "Physical"
        CORPORATE = "corporate", "Corporate"

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="enrollments")
    service = models.ForeignKey("services.Service", on_delete=models.PROTECT, related_name="enrollments")
    organisation = models.ForeignKey(
        "organisations.Organisation", null=True, blank=True, on_delete=models.SET_NULL, related_name="enrollments"
    )
    mode = models.CharField(max_length=20, choices=Mode.choices, default=Mode.ONLINE)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    admin_note = models.TextField(blank=True)

    amount_due = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    amount_paid = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, help_text="Total received so far (M-PESA part payments add up)."
    )
    payment_status = models.CharField(
        max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID, db_index=True
    )
    payment_reference = models.CharField("M-PESA / payment reference", max_length=40, blank=True)
    payment_phone = models.CharField(max_length=30, blank=True)
    payment_submitted_at = models.DateTimeField(null=True, blank=True)
    payment_confirmed_at = models.DateTimeField(null=True, blank=True)
    payment_confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["student", "service"], name="unique_enrollment_per_service"),
        ]

    def __str__(self):
        return f"{self.student.full_name} → {self.service.code}"

    def get_absolute_url(self):
        return reverse("learning:enrollment", args=[self.pk])

    # Progress --------------------------------------------------------------
    @property
    def completed_unit_ids(self):
        return set(self.progress.values_list("unit_id", flat=True))

    @property
    def progress_percent(self):
        total = self.service.units.count()
        if not total:
            return 0
        done = self.progress.count()
        return round(done * 100 / total)

    @property
    def balance_due(self):
        return max(self.amount_due - (self.amount_paid or 0), 0)

    @property
    def is_paid(self):
        return self.payment_status in {self.PaymentStatus.CONFIRMED, self.PaymentStatus.WAIVED}

    @property
    def can_study(self):
        return self.status in {self.Status.ACTIVE, self.Status.COMPLETED}

    @property
    def has_certificate(self):
        return hasattr(self, "certificate")

    @property
    def is_certificate_eligible(self):
        return (
            self.can_study
            and self.is_paid
            and self.progress_percent == 100
            and not self.has_certificate
        )

    # State changes -----------------------------------------------------------
    def approve(self):
        self.status = self.Status.ACTIVE
        self.approved_at = timezone.now()
        self.save(update_fields=["status", "approved_at"])

    def confirm_payment(self, staff_user, waived=False):
        self.payment_status = self.PaymentStatus.WAIVED if waived else self.PaymentStatus.CONFIRMED
        self.payment_confirmed_at = timezone.now()
        self.payment_confirmed_by = staff_user
        if not waived and self.amount_paid < self.amount_due:
            self.amount_paid = self.amount_due
        self.save(update_fields=["payment_status", "payment_confirmed_at", "payment_confirmed_by", "amount_paid"])

    def mark_completed_if_done(self):
        if self.status == self.Status.ACTIVE and self.progress_percent == 100:
            self.status = self.Status.COMPLETED
            self.completed_at = timezone.now()
            self.save(update_fields=["status", "completed_at"])


class UnitProgress(models.Model):
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name="progress")
    unit = models.ForeignKey("services.Unit", on_delete=models.CASCADE, related_name="progress")
    completed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = [("enrollment", "unit")]
        ordering = ["unit__order"]
        verbose_name_plural = "unit progress"

    def __str__(self):
        return f"{self.enrollment} · {self.unit}"


class Certificate(models.Model):
    certificate_id = models.CharField(max_length=40, unique=True, editable=False)
    enrollment = models.OneToOneField(Enrollment, on_delete=models.PROTECT, related_name="certificate")
    grade = models.CharField(max_length=40, blank=True, help_text="Optional, e.g. Distinction.")
    issued_at = models.DateTimeField(default=timezone.now)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    is_revoked = models.BooleanField(default=False)
    revoked_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-issued_at"]

    def __str__(self):
        return self.certificate_id

    def get_absolute_url(self):
        return reverse("core:certificate", args=[self.certificate_id])

    @classmethod
    def next_certificate_id(cls):
        """Format: AFA-CERT-2026-10001."""
        prefix = f"{settings.CERTIFICATE_ID_PREFIX}-{timezone.now().year}-"
        last = (
            cls.objects.filter(certificate_id__startswith=prefix)
            .order_by("-certificate_id")
            .values_list("certificate_id", flat=True)
            .first()
        )
        number = int(last.rsplit("-", 1)[1]) + 1 if last else 10001
        return f"{prefix}{number}"

    def save(self, *args, **kwargs):
        if self.certificate_id:
            return super().save(*args, **kwargs)
        for _ in range(5):
            self.certificate_id = self.next_certificate_id()
            try:
                with transaction.atomic():
                    return super().save(*args, **kwargs)
            except IntegrityError:
                self.certificate_id = ""
        raise IntegrityError("Could not allocate a unique Certificate ID.")

    @property
    def student(self):
        return self.enrollment.student

    @property
    def service(self):
        return self.enrollment.service
