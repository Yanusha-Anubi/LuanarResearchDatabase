"""A single table that proves every protected view refuses the wrong caller.

Each row is one route, one caller, one expected outcome. New views should add a
row here: the point is that access rules are asserted in one place.
"""

import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from apps.academics.models import (
    AcademicYear,
    Department,
    Faculty,
    Programme,
    StaffProfile,
    StudentProfile,
)
from apps.repository.models import Project, ProjectDocument, ResearchField

User = get_user_model()

FAST_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
MEDIA_ROOT = tempfile.mkdtemp(prefix="rdms-access-media-")


@override_settings(MEDIA_ROOT=MEDIA_ROOT, PASSWORD_HASHERS=FAST_HASHERS)
class AccessMatrixTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        faculty = Faculty.objects.create(name="Faculty", code="F")
        department = Department.objects.create(faculty=faculty, name="Dept", code="D")
        programme = Programme.objects.create(
            department=department, name="Prog", code="P", level="DEGREE"
        )
        year = AcademicYear.objects.create(
            label="2025/2026", start_date="2025-08-01", end_date="2026-07-31", is_current=True
        )
        field = ResearchField.objects.create(name="Field")

        def student(username, registration):
            user = User.objects.create_user(username=username, password="x", role="STUDENT")
            return user, StudentProfile.objects.create(
                user=user, registration_number=registration, programme=programme,
                admission_year=year, year_of_study=4,
            )

        def staff(username, number, staff_type, supervise=False):
            user = User.objects.create_user(username=username, password="x", role=staff_type)
            return user, StaffProfile.objects.create(
                user=user, staff_number=number, staff_type=staff_type,
                department=department, can_supervise=supervise,
            )

        cls.student_user, cls.student = student("m-student", "REG-1")
        cls.other_student_user, cls.other_student = student("m-other", "REG-2")
        cls.third_user, cls.third_student = student("m-third", "REG-3")
        cls.fourth_user, cls.fourth_student = student("m-fourth", "REG-4")
        cls.supervisor_user, cls.supervisor = staff("m-super", "S-1", "LECTURER", True)
        cls.other_supervisor_user, cls.other_supervisor = staff("m-super2", "S-2", "LECTURER", True)
        cls.librarian_user, cls.librarian = staff("m-lib", "L-1", "LIBRARIAN")

        cls.published = Project.objects.create(
            student=cls.student, supervisor=cls.supervisor,
            title="Published work", abstract="x",
            academic_year=year, research_field=field,
            status="PUBLISHED", submitted_at="2026-01-05T09:00:00Z",
            published_at="2026-02-01T09:00:00Z", access_level="PUBLIC",
        )
        cls.restricted = Project.objects.create(
            student=cls.other_student, supervisor=cls.other_supervisor,
            title="Restricted work", abstract="x",
            academic_year=year, research_field=field,
            status="PUBLISHED", submitted_at="2026-01-05T09:00:00Z",
            published_at="2026-02-01T09:00:00Z", access_level="RESTRICTED",
        )
        cls.awaiting = Project.objects.create(
            student=cls.third_student, supervisor=cls.other_supervisor,
            title="Awaiting review", abstract="x",
            academic_year=year, research_field=field,
            status="SUBMITTED", submitted_at="2026-01-05T09:00:00Z",
        )
        cls.draft = Project.objects.create(
            student=cls.fourth_student, supervisor=cls.other_supervisor,
            title="Draft record", abstract="x",
            academic_year=year, research_field=field,
            status="DRAFT",
        )
        cls.document = ProjectDocument.objects.create(
            project=cls.published,
            file=SimpleUploadedFile("a.pdf", b"%PDF-1.4 real"),
            uploaded_by=cls.student_user,
        )

    def test_access_matrix(self):
        matrix = [
            # (path, caller, expected status)
            ("/repository/", None, 302),
            ("/repository/", "student", 200),
            ("/repository/", "supervisor", 200),
            ("/repository/records/{published}/", None, 302),
            ("/repository/records/{published}/", "student", 200),
            ("/repository/records/{restricted}/", "student", 404),
            ("/repository/records/{restricted}/", "librarian", 200),
            ("/repository/documents/{document}/", "student", 200),
            ("/repository/documents/{document}/", None, 302),
            ("/repository/project/", None, 302),
            ("/repository/project/", "student", 200),
            ("/repository/project/", "supervisor", 403),
            ("/repository/reviews/", "student", 403),
            ("/repository/reviews/", "supervisor", 200),
            ("/repository/reviews/{awaiting}/", "supervisor", 404),
            ("/repository/catalogue/", "supervisor", 403),
            ("/repository/catalogue/", "librarian", 200),
            ("/repository/catalogue/{draft}/", "librarian", 404),
            ("/dashboard/", None, 302),
            ("/dashboard/", "student", 200),
            ("/dashboard/", "supervisor", 200),
            ("/dashboard/", "librarian", 200),
            ("/dashboard/reports/", "student", 403),
            ("/dashboard/reports/", "supervisor", 403),
            ("/dashboard/reports/", "librarian", 200),
            ("/dashboard/reports/export.csv", "student", 403),
            ("/dashboard/reports/export.csv", "librarian", 200),
            ("/notifications/", None, 302),
            ("/notifications/", "student", 200),
            ("/admin/", "student", 302),
        ]

        for path, caller, expected in matrix:
            path = path.format(
                published=self.published.pk,
                restricted=self.restricted.pk,
                awaiting=self.awaiting.pk,
                draft=self.draft.pk,
                document=self.document.pk,
            )
            with self.subTest(path=path, caller=caller):
                self.client.logout()
                if caller is not None:
                    self.client.force_login(getattr(self, f"{caller}_user"))
                response = self.client.get(path)
                self.assertEqual(
                    response.status_code,
                    expected,
                    msg=f"{caller or 'anonymous'} on {path}",
                )

    def test_media_urls_are_not_served_directly(self):
        """Documents are only obtainable through the permission-checked view."""
        response = self.client.get("/media/projects/REG-1/a.pdf")
        self.assertEqual(response.status_code, 404)


@override_settings(MEDIA_ROOT=MEDIA_ROOT, PASSWORD_HASHERS=FAST_HASHERS)
class FileContentTests(TestCase):
    """An extension can be renamed; the file signature cannot."""

    @classmethod
    def setUpTestData(cls):
        faculty = Faculty.objects.create(name="Faculty", code="F")
        department = Department.objects.create(faculty=faculty, name="Dept", code="D")
        programme = Programme.objects.create(
            department=department, name="Prog", code="P", level="DEGREE"
        )
        year = AcademicYear.objects.create(
            label="2025/2026", start_date="2025-08-01", end_date="2026-07-31", is_current=True
        )
        field = ResearchField.objects.create(name="Field")
        cls.user = User.objects.create_user(username="f-student", password="x", role="STUDENT")
        supervisor_user = User.objects.create_user(
            username="f-supervisor", password="x", role="LECTURER"
        )
        supervisor = StaffProfile.objects.create(
            user=supervisor_user,
            staff_number="STAFF-F",
            staff_type="LECTURER",
            department=department,
            can_supervise=True,
        )
        student = StudentProfile.objects.create(
            user=cls.user, registration_number="REG-F", programme=programme,
            admission_year=year, year_of_study=4,
        )
        cls.project = Project.objects.create(
            student=student, supervisor=supervisor,
            title="File test", abstract="x",
            academic_year=year, research_field=field,
        )

    def build(self, name, content):
        return ProjectDocument(
            project=self.project,
            file=SimpleUploadedFile(name, content),
            uploaded_by=self.user,
        )

    def test_a_renamed_file_is_rejected(self):
        from django.core.exceptions import ValidationError

        document = self.build("malware.pdf", b"MZ\x90\x00 this is an executable")
        with self.assertRaises(ValidationError):
            document.full_clean()

    def test_a_real_pdf_is_accepted(self):
        document = self.build("real.pdf", b"%PDF-1.4 content")
        document.full_clean()
        document.save()
        self.assertEqual(document.version, 1)

    def test_a_real_docx_is_accepted(self):
        document = self.build("real.docx", b"PK\x03\x04 rest of a zip")
        document.full_clean()
        document.save()
        self.assertEqual(document.pk is not None, True)
