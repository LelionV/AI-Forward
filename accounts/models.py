from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import IntegrityError, models, transaction
from django.utils import timezone


class UserManager(BaseUserManager):
    """Users sign in with their email address instead of a username."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", User.Role.ADMIN)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "student", "Student"
        EMPLOYEE = "employee", "Employee"
        ORG_ADMIN = "org_admin", "Organisation Coordinator"
        ADMIN = "admin", "Administrator"

    username = None
    first_name = None
    last_name = None

    email = models.EmailField("email address", unique=True)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    objects = UserManager()

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} <{self.email}>"

    def get_full_name(self):
        return self.full_name

    def get_short_name(self):
        return self.full_name.split(" ")[0] if self.full_name else self.email

    # Convenience role checks used throughout templates and views
    @property
    def is_platform_admin(self):
        return self.is_staff or self.role == self.Role.ADMIN

    @property
    def is_org_admin(self):
        return self.role == self.Role.ORG_ADMIN

    @property
    def is_learner(self):
        return hasattr(self, "student_profile")


class StudentProfile(models.Model):
    """Learner record. Employees enrolled by an organisation also get one."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        SUSPENDED = "suspended", "Suspended"

    class Background(models.TextChoices):
        SECONDARY = "secondary", "Secondary School Graduate"
        UNIVERSITY = "university", "University / College Student"
        PROFESSIONAL = "professional", "Working Professional"
        ENTREPRENEUR = "entrepreneur", "Entrepreneur / Business Owner"

    class Mode(models.TextChoices):
        ONLINE = "online", "Online Training"
        PHYSICAL = "physical", "Physical Cohort"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="student_profile")
    student_id = models.CharField(max_length=32, unique=True, editable=False)
    country = models.CharField(max_length=80, default="Kenya")
    city = models.CharField(max_length=80, blank=True)
    background = models.CharField(max_length=20, choices=Background.choices, default=Background.UNIVERSITY)
    preferred_mode = models.CharField(max_length=20, choices=Mode.choices, default=Mode.ONLINE)
    date_of_birth = models.DateField(null=True, blank=True)
    bio = models.TextField(blank=True)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True, help_text="Shown to the student when rejected or suspended.")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.student_id} · {self.user.full_name}"

    @property
    def is_approved(self):
        return self.status == self.Status.APPROVED

    @classmethod
    def next_student_id(cls):
        """Format: AFA-2026-0001, sequence restarts each year."""
        prefix = f"{settings.STUDENT_ID_PREFIX}-{timezone.now().year}-"
        last = (
            cls.objects.filter(student_id__startswith=prefix)
            .order_by("-student_id")
            .values_list("student_id", flat=True)
            .first()
        )
        number = int(last.rsplit("-", 1)[1]) + 1 if last else 1
        return f"{prefix}{number:04d}"

    def save(self, *args, **kwargs):
        if self.student_id:
            return super().save(*args, **kwargs)
        # Retry in the unlikely event two registrations race for the same number.
        for _ in range(5):
            self.student_id = self.next_student_id()
            try:
                with transaction.atomic():
                    return super().save(*args, **kwargs)
            except IntegrityError:
                self.student_id = ""
        raise IntegrityError("Could not allocate a unique Student ID.")

    def set_status(self, status, reviewer, note=""):
        self.status = status
        self.reviewed_by = reviewer
        self.reviewed_at = timezone.now()
        self.review_note = note
        self.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_note", "updated_at"])
