from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.models import TimeStampedModel


class Faculty(TimeStampedModel):
    """Top-level academic division, e.g. Faculty of Agriculture."""

    name = models.CharField(max_length=150, unique=True)
    code = models.CharField(max_length=10, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "faculties"

    def __str__(self):
        return f"{self.code} - {self.name}"


class Department(TimeStampedModel):
    """Academic department, belonging to exactly one faculty."""

    faculty = models.ForeignKey(
        Faculty,
        on_delete=models.PROTECT,
        related_name="departments",
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=10)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["faculty", "code"],
                name="uniq_department_code_per_faculty",
            ),
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"


class Programme(TimeStampedModel):
    """Programme of study offered by a department."""

    class Level(models.TextChoices):
        #CERTIFICATE = "CERTIFICATE", "Certificate"
        #DIPLOMA = "DIPLOMA", "Diploma"
        DEGREE = "DEGREE", "Bachelor's degree"
        #MASTERS = "MASTERS", "Master's degree"
       # PHD = "PHD", "Doctorate"

    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="programmes",
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=20)
    level = models.CharField(max_length=20, choices=Level.choices)
    duration_years = models.PositiveSmallIntegerField(
        default=4,
        validators=[MinValueValidator(1), MaxValueValidator(8)],
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["department", "code"],
                name="uniq_programme_code_per_department",
            ),
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"


class AcademicYear(TimeStampedModel):
    """An academic session, e.g. 2025/2026.

    Exactly one row may be flagged current at a time, enforced by a partial
    unique constraint rather than by application code.
    """

    label = models.CharField(
        max_length=9,
        unique=True,
        help_text="Session label, for example 2025/2026.",
    )
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_current"],
                condition=models.Q(is_current=True),
                name="single_current_academic_year",
            ),
            models.CheckConstraint(
                condition=models.Q(end_date__gt=models.F("start_date")),
                name="academic_year_end_after_start",
            ),
        ]

    def __str__(self):
        return self.label


class StaffProfile(TimeStampedModel):
    """Role-specific record for a member of staff."""

    class StaffType(models.TextChoices):
        LECTURER = "LECTURER", "Lecturer"
        LIBRARIAN = "LIBRARIAN", "Librarian"
        DEPARTMENT_STAFF = "DEPARTMENT_STAFF", "Department staff"
        ADMINISTRATOR = "ADMINISTRATOR", "Administrator"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="staff_profile",
    )
    staff_number = models.CharField(max_length=30, unique=True)
    staff_type = models.CharField(max_length=20, choices=StaffType.choices)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="staff_profiles",
        null=True,
        blank=True,
        help_text="Left empty for units not attached to an academic department, such as the library.",
    )
    job_title = models.CharField(max_length=120, blank=True)
    can_supervise = models.BooleanField(
        default=False,
        help_text="Supervision is a capability, not a role: only lecturers may hold it.",
    )
    phone = models.CharField(max_length=20, blank=True)

    def clean(self):
        super().clean()
        if self.user_id and self.user.role != self.staff_type:
            raise ValidationError(
                {"staff_type": "Staff type must match the role of the linked user."}
            )

    class Meta:
        ordering = ["staff_number"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(can_supervise=False)
                    | models.Q(staff_type="LECTURER")
                ),
                name="only_lecturers_can_supervise",
            ),
        ]

    @property
    def is_librarian(self):
        """Librarians do the cataloguing stage; lecturers do the review stage."""
        return self.staff_type == self.StaffType.LIBRARIAN

    def __str__(self):
        return f"{self.staff_number} - {self.user.get_full_name() or self.user.username}"


class StudentProfile(TimeStampedModel):
    """Role-specific record for a student."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="student_profile",
    )
    registration_number = models.CharField(max_length=30, unique=True)
    programme = models.ForeignKey(
        Programme,
        on_delete=models.PROTECT,
        related_name="student_profiles",
    )
    admission_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.PROTECT,
        related_name="admitted_students",
    )
    year_of_study = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(10)],
    )
    phone = models.CharField(max_length=20, blank=True)

    class Meta:
        ordering = ["registration_number"]

    def __str__(self):
        return f"{self.registration_number} - {self.user.get_full_name() or self.user.username}"
