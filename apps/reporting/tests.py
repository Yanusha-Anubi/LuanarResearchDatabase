"""Tests for statistics, download counts and CSV export."""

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
MEDIA_ROOT = tempfile.mkdtemp(prefix="rdms-report-media-")


def build_world():
    faculty = Faculty.objects.create(name="Faculty of Agriculture", code="FA")
    department = Department.objects.create(faculty=faculty, name="Crop Science", code="CS")
    programme = Programme.objects.create(
        department=department, name="BSc Agriculture", code="BSAG", level="DEGREE"
    )
    year = AcademicYear.objects.create(
        label="2025/2026", start_date="2025-08-01", end_date="2026-07-31", is_current=True
    )
    field = ResearchField.objects.create(name="Agronomy")
    return faculty, department, programme, year, field


def make_student(registration, programme, year, username=None):
    user = User.objects.create_user(
        username=username or registration, password="x",
        first_name="Stud", last_name=registration, role="STUDENT",
    )
    profile = StudentProfile.objects.create(
        user=user, registration_number=registration, programme=programme,
        admission_year=year, year_of_study=4,
    )
    return user, profile


def make_supervisor(staff_number, department):
    user = User.objects.create_user(
        username=staff_number, password="x", role="LECTURER",
        first_name="Staff", last_name=staff_number,
    )
    return StaffProfile.objects.create(
        user=user, staff_number=staff_number, staff_type="LECTURER",
        department=department, can_supervise=True,
    )


def make_librarian(staff_number, department):
    user = User.objects.create_user(
        username=staff_number, password="x", role="LIBRARIAN",
        first_name="Lib", last_name=staff_number,
    )
    profile = StaffProfile.objects.create(
        user=user, staff_number=staff_number, staff_type="LIBRARIAN",
        department=department,
    )
    return user, profile


@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class ReportTests(TestCase):
    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def setUp(self):
        (
            self.faculty,
            self.department,
            self.programme,
            self.year,
            self.field,
        ) = build_world()
        self.supervisor = make_supervisor("STAFF-R1", self.department)
        self.librarian_user, self.librarian = make_librarian("LIB-R1", self.department)
        self.admin_user = User.objects.create_user(
            username="admin-r1", password="x", role="ADMINISTRATOR", is_staff=True
        )

        self.draft = self.make_project("Draft project", "DRAFT", "BSC/R/1")
        self.submitted = self.make_project(
            "Submitted project", "SUBMITTED", "BSC/R/2", submitted="2026-01-05T09:00:00Z"
        )
        self.approved = self.make_project(
            "Approved project", "APPROVED", "BSC/R/3", submitted="2026-01-05T09:00:00Z"
        )
        self.published = self.make_project(
            "Published project", "PUBLISHED", "BSC/R/4",
            submitted="2026-01-05T09:00:00Z", published="2026-02-01T09:00:00Z",
        )
        self.document = ProjectDocument(
            project=self.published,
            file=SimpleUploadedFile("thesis.pdf", b"%PDF-1.4 test"),
            uploaded_by=self.published.student.user,
        )
        self.document.full_clean()
        self.document.save()

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def make_project(self, title, status, registration, submitted=None, published=None):
        _, profile = make_student(registration, self.programme, self.year)
        return Project.objects.create(
            student=profile,
            supervisor=self.supervisor,
            title=title,
            abstract="x",
            academic_year=self.year,
            research_field=self.field,
            status=status,
            submitted_at=submitted,
            published_at=published,
            access_level="PUBLIC",
        )

    def test_anonymous_cannot_open_reports(self):
        response = self.client.get("/dashboard/reports/")
        self.assertEqual(response.status_code, 302)

    def test_a_student_cannot_open_reports(self):
        self.client.force_login(self.published.student.user)
        response = self.client.get("/dashboard/reports/")
        self.assertEqual(response.status_code, 403)

    def test_a_lecturer_cannot_open_reports(self):
        self.client.force_login(self.supervisor.user)
        response = self.client.get("/dashboard/reports/")
        self.assertEqual(response.status_code, 403)

    def test_the_library_can_open_reports(self):
        self.client.force_login(self.librarian_user)
        response = self.client.get("/dashboard/reports/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_projects"], 4)
        self.assertEqual(response.context["published"], 1)
        self.assertEqual(response.context["awaiting_review"], 1)
        self.assertEqual(response.context["awaiting_catalogue"], 1)

    def test_an_administrator_can_open_reports(self):
        self.client.force_login(self.admin_user)
        response = self.client.get("/dashboard/reports/")
        self.assertEqual(response.status_code, 200)

    def test_approval_rate_counts_only_work_that_entered_review(self):
        self.client.force_login(self.librarian_user)
        response = self.client.get("/dashboard/reports/")

        # three projects left draft; two of them are approved or published
        self.assertEqual(response.context["approval_rate"], 67)

    def test_statistics_group_by_department_and_year(self):
        self.client.force_login(self.librarian_user)
        response = self.client.get("/dashboard/reports/")

        departments = list(response.context["by_department"])
        self.assertEqual(len(departments), 1)
        self.assertEqual(departments[0]["total"], 4)
        self.assertEqual(departments[0]["published"], 1)

        years = list(response.context["by_year"])
        self.assertEqual(years[0]["academic_year__label"], "2025/2026")

    def test_downloads_are_counted(self):
        self.client.force_login(self.librarian_user)
        url = f"/repository/documents/{self.document.pk}/"

        self.client.get(url)
        self.client.get(url)

        self.document.refresh_from_db()
        self.assertEqual(self.document.download_count, 2)

        response = self.client.get("/dashboard/reports/")
        self.assertEqual(response.context["total_downloads"], 2)

    def test_csv_export_lists_projects(self):
        self.client.force_login(self.librarian_user)

        response = self.client.get("/dashboard/reports/export.csv")

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        body = response.content.decode("utf-8")
        self.assertIn("Title,Student,Registration", body)
        self.assertIn("Published project", body)
        self.assertIn("Approved project", body)

    def test_csv_export_is_protected(self):
        self.client.force_login(self.supervisor.user)
        response = self.client.get("/dashboard/reports/export.csv")
        self.assertEqual(response.status_code, 403)

    def test_reports_link_appears_for_the_library(self):
        self.client.force_login(self.librarian_user)
        response = self.client.get("/dashboard/")
        self.assertContains(response, "Reports")


class DashboardFallbackTests(TestCase):
    """An account without a profile gets no dashboard, and no figures either."""

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def setUp(self):
        build_world()

    def test_an_account_without_a_profile_is_not_shown_administrator_figures(self):
        user = User.objects.create_user(username="orphan", password="x", role="LECTURER")
        self.client.force_login(user)

        response = self.client.get("/dashboard/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "not set up yet")
        self.assertNotContains(response, "Projects by status")

    def test_a_staff_administrator_still_gets_the_overview(self):
        user = User.objects.create_user(
            username="staff-admin", password="x", role="ADMINISTRATOR", is_staff=True
        )
        self.client.force_login(user)

        response = self.client.get("/dashboard/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Projects by status")
