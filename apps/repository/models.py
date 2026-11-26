"""The research repository: projects, classification and documents.

Ownership is direct. At LUANAR a student's special project is his or her own
work, so a project belongs to exactly one student and there is no authorship
list. A supervisor, by contrast, may supervise many projects, which is why the
supervisor is a foreign key rather than a one-to-one relation.
"""

import hashlib
from pathlib import Path as FilePath

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Max
from django.db.models.functions import Lower

from apps.academics.models import AcademicYear, StaffProfile, StudentProfile
from apps.core.models import TimeStampedModel

ALLOWED_DOCUMENT_SUFFIXES = {".pdf", ".doc", ".docx"}

# The first bytes of a real file. An extension can be renamed; the
# signature cannot be faked by simply changing the name.
FILE_SIGNATURES = {
    ".pdf": (b"%PDF",),
    ".docx": (b"PK\x03\x04",),
    ".doc": (b"\xd0\xcf\x11\xe0",),
}
MAX_DOCUMENT_BYTES = 20 * 1024 * 1024  # 20 MB


class ResearchField(TimeStampedModel):
    """Broad discipline used to classify and browse research."""

    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="uniq_research_field_name_case_insensitive",
            ),
        ]

    def __str__(self):
        return self.name


class Keyword(TimeStampedModel):
    """A descriptor attached to a project."""

    name = models.CharField(max_length=60, unique=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="uniq_keyword_name_case_insensitive",
            ),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.name = self.name.strip()
        super().save(*args, **kwargs)


class Project(TimeStampedModel):
    """A student's special project.

    ``student`` is a one-to-one relation: a student owns one project, and the
    database refuses a second one. ``supervisor`` is a foreign key: one member of
    staff supervises many projects over time.
    """

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SUBMITTED = "SUBMITTED", "Submitted"
        REVISION_REQUIRED = "REVISION_REQUIRED", "Revision required"
        METADATA_REVISION = "METADATA_REVISION", "Metadata revision required"
        APPROVED = "APPROVED", "Approved"
        PUBLISHED = "PUBLISHED", "Published"

    class AccessLevel(models.TextChoices):
        PUBLIC = "PUBLIC", "Public"
        INTERNAL = "INTERNAL", "Internal (LUANAR only)"
        RESTRICTED = "RESTRICTED", "Restricted"

    student = models.OneToOneField(
        StudentProfile,
        on_delete=models.PROTECT,
        related_name="project",
    )
    supervisor = models.ForeignKey(
        StaffProfile,
        on_delete=models.PROTECT,
        related_name="supervised_projects",
        help_text="A member of staff may supervise several projects.",
    )
    title = models.CharField(max_length=250)
    abstract = models.TextField()
    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.PROTECT,
        related_name="projects",
        help_text="The academic year in which the project is undertaken.",
    )
    research_field = models.ForeignKey(
        ResearchField,
        on_delete=models.PROTECT,
        related_name="projects",
    )
    keywords = models.ManyToManyField(
        Keyword,
        blank=True,
        related_name="projects",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )
    access_level = models.CharField(
        max_length=20,
        choices=AccessLevel.choices,
        default=AccessLevel.INTERNAL,
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Set when the library publishes the record.",
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(submitted_at__isnull=True)
                | ~models.Q(status="DRAFT"),
                name="submitted_projects_have_a_timestamp",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="PUBLISHED")
                | models.Q(published_at__isnull=False),
                name="published_projects_have_a_timestamp",
            ),
        ]

    def __str__(self):
        return self.title

    @property
    def department(self):
        """Derived, never stored: the department of the student's programme."""
        return self.student.programme.department

    @property
    def student_name(self):
        return self.student.user.get_full_name() or self.student.user.username

    @property
    def is_editable(self):
        """Only a draft, or work returned for revision, may be edited."""
        return self.status in {
            self.Status.DRAFT,
            self.Status.REVISION_REQUIRED,
            self.Status.METADATA_REVISION,
        }

    @property
    def is_under_review(self):
        return self.status == self.Status.SUBMITTED

    def clean(self):
        super().clean()
        if self.supervisor_id and not self.supervisor.can_supervise:
            raise ValidationError(
                {
                    "supervisor": (
                        "This member of staff is not flagged as able to supervise. "
                        "Set can_supervise on the staff profile first."
                    )
                }
            )


def document_upload_path(instance, filename):
    registration = instance.project.student.registration_number
    safe_registration = registration.replace("/", "-")
    return f"projects/{safe_registration}/{filename}"


class ProjectDocument(TimeStampedModel):
    """A versioned file uploaded against a project."""

    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        related_name="documents",
    )
    file = models.FileField(upload_to=document_upload_path)
    original_name = models.CharField(max_length=255, blank=True)
    size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    checksum = models.CharField(
        max_length=64,
        blank=True,
        help_text="SHA-256 of the uploaded file, used to detect tampering.",
    )
    version = models.PositiveSmallIntegerField(default=0, editable=False)
    download_count = models.PositiveIntegerField(
        default=0,
        editable=False,
        help_text="How many times the file has been downloaded.",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_documents",
    )

    class Meta:
        ordering = ["project", "version"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "version"],
                name="uniq_document_version_per_project",
            ),
        ]

    def __str__(self):
        return f"{self.project.title} v{self.version}"

    def clean(self):
        super().clean()
        if not self.file:
            return

        suffix = FilePath(self.file.name).suffix.lower()
        if suffix not in ALLOWED_DOCUMENT_SUFFIXES:
            raise ValidationError(
                {
                    "file": (
                        "Unsupported file type. Upload a PDF or Word document "
                        f"({', '.join(sorted(ALLOWED_DOCUMENT_SUFFIXES))})."
                    )
                }
            )

        if self.file.size and self.file.size > MAX_DOCUMENT_BYTES:
            raise ValidationError(
                {"file": "File is larger than the 20 MB limit."}
            )

        signatures = FILE_SIGNATURES.get(suffix)
        if signatures:
            self.file.seek(0)
            head = self.file.read(8)
            self.file.seek(0)
            if not any(head.startswith(signature) for signature in signatures):
                raise ValidationError(
                    {
                        "file": (
                            "This file does not look like a real PDF or Word document. "
                            "It may have been renamed."
                        )
                    }
                )

    def save(self, *args, **kwargs):
        if self._state.adding:
            latest = (
                ProjectDocument.objects.filter(project=self.project)
                .aggregate(max_version=Max("version"))
                .get("max_version")
                or 0
            )
            self.version = latest + 1

        if self.file:
            if not self.original_name:
                self.original_name = FilePath(self.file.name).name
            if self.size_bytes is None:
                self.size_bytes = self.file.size
            if not self.checksum:
                hasher = hashlib.sha256()
                self.file.seek(0)
                for chunk in self.file.chunks():
                    hasher.update(chunk)
                self.file.seek(0)
                self.checksum = hasher.hexdigest()

        super().save(*args, **kwargs)


class ProjectReview(TimeStampedModel):
    """One supervision decision, kept forever as part of the audit trail.

    A decision is either approval or a return for revision. There is no
    rejection state: work that is not approved always comes back to the student.
    """

    class Decision(models.TextChoices):
        # supervisor decisions
        APPROVED = "APPROVED", "Approved"
        REVISION_REQUIRED = "REVISION_REQUIRED", "Revision required"
        # librarian decisions
        PUBLISHED = "PUBLISHED", "Published to the repository"
        METADATA_REVISION = "METADATA_REVISION", "Returned for metadata revision"
        WITHDRAWN = "WITHDRAWN", "Withdrawn from the repository"

    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        related_name="reviews",
    )
    reviewer = models.ForeignKey(
        StaffProfile,
        on_delete=models.PROTECT,
        related_name="reviews_given",
    )
    decision = models.CharField(max_length=20, choices=Decision.choices)
    comment = models.TextField(help_text="Required: the student must know what to change.")
    previous_status = models.CharField(max_length=20, editable=False)
    new_status = models.CharField(max_length=20, editable=False)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "review"
        verbose_name_plural = "reviews"

    def __str__(self):
        return f"{self.project.title} - {self.get_decision_display()}"
