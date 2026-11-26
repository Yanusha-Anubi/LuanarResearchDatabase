"""Tests for the repository: ownership, supervision and document rules."""

import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings

from apps.academics.models import (
    AcademicYear,
    Department,
    Faculty,
    Programme,
    StaffProfile,
    StudentProfile,
)

from .forms import ProjectForm
from .models import Keyword, Project, ProjectDocument, ResearchField

User = get_user_model()

FAST_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
MEDIA_ROOT = tempfile.mkdtemp(prefix="rdms-test-media-")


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


def make_supervisor(staff_number, department, can_supervise=True):
    user = User.objects.create_user(
        username=staff_number, password="x", role="LECTURER",
        first_name="Staff", last_name=staff_number,
    )
    return StaffProfile.objects.create(
        user=user, staff_number=staff_number, staff_type="LECTURER",
        department=department, can_supervise=can_supervise,
    )


@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class ProjectTests(TestCase):
    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def setUp(self):
        (
            self.faculty,
            self.department,
            self.programme,
            self.year,
            self.field,
        ) = build_world()
        self.student_user, self.student = make_student("BSC/2025/001", self.programme, self.year)
        self.supervisor = make_supervisor("STAFF-1", self.department)

    def make_project(self, student, title="Soil fertility study", supervisor=None):
        return Project.objects.create(
            student=student,
            supervisor=supervisor if supervisor is not None else self.supervisor,
            title=title,
            abstract="A study of soil fertility.",
            academic_year=self.year,
            research_field=self.field,
        )

    def test_a_student_owns_exactly_one_project(self):
        self.make_project(self.student)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.make_project(self.student, title="A second project")

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_one_supervisor_can_supervise_many_projects(self):
        _, second_student = make_student("BSC/2025/002", self.programme, self.year)

        first = self.make_project(self.student, title="Project one")
        second = self.make_project(second_student, title="Project two")

        self.assertEqual(first.supervisor, self.supervisor)
        self.assertEqual(second.supervisor, self.supervisor)
        self.assertEqual(self.supervisor.supervised_projects.count(), 2)

    def test_department_is_derived_from_the_student(self):
        project = self.make_project(self.student)
        self.assertEqual(project.department, self.department)

    def test_keywords_can_be_attached(self):
        project = self.make_project(self.student)
        soil = Keyword.objects.create(name="soil")
        project.keywords.add(soil)
        self.assertEqual(list(project.keywords.values_list("name", flat=True)), ["soil"])

    def test_supervisor_must_be_allowed_to_supervise(self):
        staff_user = User.objects.create_user(
            username="STAFF-2", password="x", role="LECTURER"
        )
        not_allowed = StaffProfile.objects.create(
            user=staff_user, staff_number="STAFF-2", staff_type="LECTURER",
            department=self.department, can_supervise=False,
        )
        project = Project(
            student=self.student,
            supervisor=not_allowed,
            title="Invalid supervision",
            abstract="x",
            academic_year=self.year,
            research_field=self.field,
        )
        with self.assertRaises(ValidationError):
            project.full_clean()


@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class ProjectDocumentTests(TestCase):
    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def setUp(self):
        (
            self.faculty,
            self.department,
            self.programme,
            self.year,
            self.field,
        ) = build_world()
        self.student_user, self.student = make_student("BSC/2025/010", self.programme, self.year)
        self.supervisor = make_supervisor("STAFF-DOC-1", self.department)
        self.project = Project.objects.create(
            student=self.student,
            supervisor=self.supervisor,
            title="Document project",
            abstract="x",
            academic_year=self.year,
            research_field=self.field,
        )

    def upload(self, name="proposal.pdf", content=b"%PDF-1.4 test"):
        return ProjectDocument(
            project=self.project,
            file=SimpleUploadedFile(name, content),
            uploaded_by=self.student_user,
        )

    def test_version_increments_per_project(self):
        first = self.upload("one.pdf")
        first.full_clean()
        first.save()

        second = self.upload("two.pdf")
        second.full_clean()
        second.save()

        self.assertEqual(first.version, 1)
        self.assertEqual(second.version, 2)

    def test_checksum_is_recorded(self):
        document = self.upload()
        document.full_clean()
        document.save()
        self.assertEqual(len(document.checksum), 64)
        self.assertEqual(document.size_bytes, len(b"%PDF-1.4 test"))

    def test_unsupported_file_type_is_rejected(self):
        document = self.upload("malware.exe", b"MZ")
        with self.assertRaises(ValidationError):
            document.full_clean()

    def test_oversized_file_is_rejected(self):
        document = self.upload("huge.pdf", b"x" * (21 * 1024 * 1024))
        with self.assertRaises(ValidationError):
            document.full_clean()

class ResearchFieldFormTests(TestCase):
    """Students type their own field; case variants must reuse one row."""

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def setUp(self):
        (
            self.faculty,
            self.department,
            self.programme,
            self.year,
            self.field,
        ) = build_world()
        self.user, self.student = make_student(
            "BSC/2025/050", self.programme, self.year
        )
        self.supervisor = make_supervisor("STAFF-FORM-1", self.department)

    def submit(self, field_name, title="Weed control trial"):
        form = ProjectForm(
            data={
                "title": title,
                "abstract": "An abstract.",
                "academic_year": self.year.pk,
                "supervisor": self.supervisor.pk,
                "research_field": field_name,
                "keywords": [],
            },
            student=self.student,
        )
        self.assertTrue(form.is_valid(), form.errors)
        return form.save()

    def test_new_field_is_registered(self):
        project = self.submit("Plant Pathology")
        self.assertEqual(project.research_field.name, "Plant Pathology")

    def test_existing_field_is_reused_ignoring_case(self):
        ResearchField.objects.create(name="Crop Science")
        before = ResearchField.objects.count()

        project = self.submit("crop science")

        self.assertEqual(project.research_field.name, "Crop Science")
        self.assertEqual(ResearchField.objects.count(), before)

    def test_whitespace_is_collapsed(self):
        project = self.submit("  Plant   Breeding ")
        self.assertEqual(project.research_field.name, "Plant Breeding")

    def test_supervisor_is_required(self):
        form = ProjectForm(
            data={
                "title": "Weed control trial",
                "abstract": "An abstract.",
                "academic_year": self.year.pk,
                "research_field": "Agronomy",
                "keywords": "",
            },
            student=self.student,
        )

        self.assertFalse(form.is_valid())
        self.assertIn("supervisor", form.errors)

    def test_only_active_eligible_staff_can_be_selected(self):
        inactive_user = User.objects.create_user(
            username="STAFF-FORM-2", password="x", role="LECTURER", is_active=False
        )
        StaffProfile.objects.create(
            user=inactive_user,
            staff_number="STAFF-FORM-2",
            staff_type="LECTURER",
            department=self.department,
            can_supervise=True,
        )
        not_eligible_user = User.objects.create_user(
            username="STAFF-FORM-3", password="x", role="LECTURER"
        )
        not_eligible = StaffProfile.objects.create(
            user=not_eligible_user,
            staff_number="STAFF-FORM-3",
            staff_type="LECTURER",
            department=self.department,
            can_supervise=False,
        )
        form = ProjectForm(student=self.student)

        self.assertIn(self.supervisor, form.fields["supervisor"].queryset)
        self.assertNotIn(not_eligible, form.fields["supervisor"].queryset)
        self.assertFalse(
            form.fields["supervisor"].queryset.filter(user__is_active=False).exists()
        )

    def test_form_explains_when_no_supervisors_are_available(self):
        self.supervisor.can_supervise = False
        self.supervisor.save(update_fields=["can_supervise"])

        form = ProjectForm(student=self.student)

        self.assertFalse(form.fields["supervisor"].queryset.exists())
        self.assertIn(
            "No eligible supervisors are currently available.",
            form.fields["supervisor"].help_text,
        )

@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class ProjectViewTests(TestCase):
    """The student pages: who may open them, and what they may do."""

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def setUp(self):
        (
            self.faculty,
            self.department,
            self.programme,
            self.year,
            self.field,
        ) = build_world()
        self.user, self.student = make_student(
            "BSC/2025/060", self.programme, self.year
        )
        self.supervisor = make_supervisor("STAFF-VIEW-1", self.department)

    def project_payload(self, **overrides):
        data = {
            "title": "Weed control in maize",
            "abstract": "An abstract.",
            "academic_year": self.year.pk,
            "supervisor": self.supervisor.pk,
            "research_field": "Agronomy",
            "keywords": "soil, maize",
        }
        data.update(overrides)
        return data

    def test_anonymous_visitor_is_sent_to_login(self):
        response = self.client.get("/repository/project/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.headers["Location"])

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_administrator_without_student_profile_is_refused(self):
        administrator = User.objects.create_user(
            username="admin-view", password="x",
            role="ADMINISTRATOR", is_staff=True,
        )
        self.client.force_login(administrator)
        response = self.client.get("/repository/project/")
        self.assertEqual(response.status_code, 403)

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_student_creates_their_own_project(self):
        self.client.force_login(self.user)
        response = self.client.post("/repository/project/", self.project_payload())

        self.assertEqual(response.status_code, 302)
        project = Project.objects.get(student=self.student)
        self.assertEqual(project.title, "Weed control in maize")
        self.assertEqual(project.supervisor, self.supervisor)
        self.assertEqual(project.status, "DRAFT")

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_student_cannot_create_project_without_selecting_supervisor(self):
        self.client.force_login(self.user)
        response = self.client.post(
            "/repository/project/",
            self.project_payload(supervisor=""),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Project.objects.filter(student=self.student).exists())
        self.assertContains(response, "This field is required.")

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_keywords_are_parsed_from_one_box(self):
        self.client.force_login(self.user)
        self.client.post(
            "/repository/project/",
            self.project_payload(keywords="Soil, Water , soil"),
        )
        project = Project.objects.get(student=self.student)
        self.assertEqual(
            sorted(project.keywords.values_list("name", flat=True)),
            ["Soil", "Water"],
        )

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_one_student_cannot_see_another_students_project(self):
        _, other_student = make_student("BSC/2025/061", self.programme, self.year)
        Project.objects.create(
            student=other_student,
            supervisor=self.supervisor,
            title="Somebody else's secret project",
            abstract="x",
            academic_year=self.year,
            research_field=self.field,
        )

        self.client.force_login(self.user)
        response = self.client.get("/repository/project/")

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Somebody else's secret project")

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_document_upload_through_the_view(self):
        self.client.force_login(self.user)
        self.client.post("/repository/project/", self.project_payload())

        upload = SimpleUploadedFile("proposal.pdf", b"%PDF-1.4 hello")
        response = self.client.post("/repository/project/document/", {"file": upload})

        self.assertEqual(response.status_code, 302)
        project = Project.objects.get(student=self.student)
        document = project.documents.get()
        self.assertEqual(document.version, 1)
        self.assertEqual(document.uploaded_by, self.user)
        self.assertEqual(document.size_bytes, len(b"%PDF-1.4 hello"))
        self.assertEqual(len(document.checksum), 64)

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_upload_page_redirects_before_a_project_exists(self):
        self.client.force_login(self.user)
        response = self.client.get("/repository/project/document/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/repository/project/")

@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class ReviewWorkflowTests(TestCase):
    """Submission, supervisor review, and the no-rejection rule."""

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def setUp(self):
        (
            self.faculty,
            self.department,
            self.programme,
            self.year,
            self.field,
        ) = build_world()
        self.student_user, self.student = make_student(
            "BSC/2025/070", self.programme, self.year
        )
        self.supervisor = make_supervisor("STAFF-70", self.department)
        self.project = Project.objects.create(
            student=self.student,
            supervisor=self.supervisor,
            title="Weed control in maize",
            abstract="An abstract.",
            academic_year=self.year,
            research_field=self.field,
        )

    def add_document(self, project=None):
        project = project or self.project
        document = ProjectDocument(
            project=project,
            file=SimpleUploadedFile("proposal.pdf", b"%PDF-1.4 test"),
            uploaded_by=project.student.user,
        )
        document.full_clean()
        document.save()
        return document

    def submit_project(self):
        self.client.force_login(self.student_user)
        return self.client.post("/repository/project/submit/")

    def review(self, decision, comment="This needs more work on the method section."):
        self.client.force_login(self.supervisor.user)
        return self.client.post(
            f"/repository/reviews/{self.project.pk}/",
            {"decision": decision, "comment": comment},
        )

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_submission_requires_a_document(self):
        self.submit_project()
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "DRAFT")

    def test_submission_requires_an_active_eligible_supervisor(self):
        self.supervisor.can_supervise = False
        self.supervisor.save(update_fields=["can_supervise"])
        self.add_document()

        self.submit_project()

        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "DRAFT")

    def test_successful_submission_is_recorded(self):
        self.add_document()
        self.submit_project()

        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "SUBMITTED")
        self.assertIsNotNone(self.project.submitted_at)

    def test_submitted_project_cannot_be_edited(self):
        self.add_document()
        self.submit_project()

        self.client.force_login(self.student_user)
        self.client.post(
            "/repository/project/",
            {
                "title": "Changed while under review",
                "abstract": "x",
                "academic_year": self.year.pk,
                "research_field": "Agronomy",
                "keywords": "",
            },
        )

        self.project.refresh_from_db()
        self.assertEqual(self.project.title, "Weed control in maize")

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_approval_records_a_review(self):
        self.add_document()
        self.submit_project()
        self.review("APPROVED", "Clear objectives and a sound method.")

        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "APPROVED")

        review = self.project.reviews.get()
        self.assertEqual(review.decision, "APPROVED")
        self.assertEqual(review.reviewer, self.supervisor)
        self.assertEqual(review.previous_status, "SUBMITTED")

    def test_returning_for_revision_reopens_the_project(self):
        self.add_document()
        self.submit_project()
        self.review("REVISION_REQUIRED", "Add a section on sampling and resubmit.")

        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "REVISION_REQUIRED")
        self.assertTrue(self.project.is_editable)

        self.client.force_login(self.student_user)
        page = self.client.get("/repository/project/")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Save details")

    def test_a_comment_is_always_required(self):
        self.add_document()
        self.submit_project()

        response = self.review("REVISION_REQUIRED", comment="ok")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.project.reviews.exists())

        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "SUBMITTED")

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_another_supervisor_cannot_open_the_project(self):
        other = make_supervisor("STAFF-71", self.department)
        self.add_document()
        self.submit_project()

        self.client.force_login(other.user)
        response = self.client.get(f"/repository/reviews/{self.project.pk}/")

        self.assertEqual(response.status_code, 404)

    def test_a_student_cannot_review(self):
        self.add_document()
        self.submit_project()

        self.client.force_login(self.student_user)
        response = self.client.get("/repository/reviews/")

        self.assertEqual(response.status_code, 403)

    def test_queue_lists_only_the_supervisors_own_projects(self):
        other_supervisor = make_supervisor("STAFF-72", self.department)
        _, other_student = make_student("BSC/2025/071", self.programme, self.year)
        other_project = Project.objects.create(
            student=other_student,
            supervisor=other_supervisor,
            title="Another supervisor's project",
            abstract="x",
            academic_year=self.year,
            research_field=self.field,
            status="SUBMITTED",
            submitted_at="2026-01-01T00:00:00Z",
        )

        self.add_document()
        self.submit_project()

        self.client.force_login(self.supervisor.user)
        response = self.client.get("/repository/reviews/")

        self.assertContains(response, "Weed control in maize")
        self.assertNotContains(response, "Another supervisor's project")

    def test_student_resubmits_after_revision(self):
        self.add_document()
        self.submit_project()
        self.review("REVISION_REQUIRED", "Please expand the literature review.")

        self.submit_project()

        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "SUBMITTED")
        self.assertEqual(self.project.reviews.count(), 1)

@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class CatalogueWorkflowTests(TestCase):
    """Librarian operations: verification, publication, withdrawal."""

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def setUp(self):
        (
            self.faculty,
            self.department,
            self.programme,
            self.year,
            self.field,
        ) = build_world()
        self.student_user, self.student = make_student(
            "BSC/2025/080", self.programme, self.year
        )
        self.supervisor = make_supervisor("STAFF-80", self.department)
        self.librarian = self.make_librarian("LIB-80")
        self.project = Project.objects.create(
            student=self.student,
            supervisor=self.supervisor,
            title="Soil moisture retention trial",
            abstract="An abstract.",
            academic_year=self.year,
            research_field=self.field,
            status="APPROVED",
            submitted_at="2026-01-05T09:00:00Z",
        )
        document = ProjectDocument(
            project=self.project,
            file=SimpleUploadedFile("proposal.pdf", b"%PDF-1.4 test"),
            uploaded_by=self.student_user,
        )
        document.full_clean()
        document.save()

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def make_librarian(self, staff_number):
        user = User.objects.create_user(
            username=staff_number, password="x", role="LIBRARIAN",
            first_name="Lib", last_name=staff_number,
        )
        return StaffProfile.objects.create(
            user=user, staff_number=staff_number,
            staff_type="LIBRARIAN", department=self.department,
        )

    def decide(self, action, access_level="PUBLIC", comment="Metadata checked and correct."):
        self.client.force_login(self.librarian.user)
        return self.client.post(
            f"/repository/catalogue/{self.project.pk}/",
            {"action": action, "access_level": access_level, "comment": comment},
        )

    def test_queue_lists_approved_records(self):
        self.client.force_login(self.librarian.user)
        response = self.client.get("/repository/catalogue/")
        self.assertContains(response, "Soil moisture retention trial")

    def test_publishing_sets_status_timestamp_and_access(self):
        self.decide("publish", access_level="PUBLIC")

        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "PUBLISHED")
        self.assertIsNotNone(self.project.published_at)
        self.assertEqual(self.project.access_level, "PUBLIC")

        review = self.project.reviews.get()
        self.assertEqual(review.decision, "PUBLISHED")
        self.assertEqual(review.reviewer, self.librarian)

    def test_returning_for_metadata_goes_back_to_the_student(self):
        self.decide("return", comment="The department name is spelled incorrectly.")

        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "METADATA_REVISION")
        self.assertTrue(self.project.is_editable)

        # the student corrects and resubmits: it returns to the library
        self.client.force_login(self.student_user)
        self.client.post("/repository/project/submit/")

        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "APPROVED")

    def test_withdrawing_a_published_record(self):
        self.decide("publish")
        self.decide("withdraw", comment="Withdrawn at the student's request.")

        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "APPROVED")
        self.assertIsNone(self.project.published_at)
        self.assertEqual(self.project.reviews.count(), 2)

    def test_comment_is_required(self):
        response = self.decide("publish", comment="ok")

        self.assertEqual(response.status_code, 200)
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "APPROVED")
        self.assertFalse(self.project.reviews.exists())

    def test_withdraw_is_refused_for_an_approved_record(self):
        self.decide("withdraw", comment="Trying to withdraw something unpublished.")

        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "APPROVED")
        self.assertFalse(self.project.reviews.exists())

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_a_lecturer_cannot_catalogue(self):
        self.client.force_login(self.supervisor.user)
        response = self.client.get("/repository/catalogue/")
        self.assertEqual(response.status_code, 403)

    def test_a_student_cannot_catalogue(self):
        self.client.force_login(self.student_user)
        response = self.client.get("/repository/catalogue/")
        self.assertEqual(response.status_code, 403)

    def test_unapproved_records_are_not_reachable(self):
        self.project.status = "DRAFT"
        self.project.submitted_at = None
        self.project.save()

        self.client.force_login(self.librarian.user)
        response = self.client.get(f"/repository/catalogue/{self.project.pk}/")

        self.assertEqual(response.status_code, 404)


class PublishedListingTests(TestCase):
    """The repository is for signed-in LUANAR users, not the open internet."""

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def setUp(self):
        (
            self.faculty,
            self.department,
            self.programme,
            self.year,
            self.field,
        ) = build_world()
        self.supervisor = make_supervisor("STAFF-90", self.department)
        self.reader = User.objects.create_user(username="reader-90", password="x")

        for index, (title, access) in enumerate(
            (
                ("Open to the university", "PUBLIC"),
                ("Internal only", "INTERNAL"),
                ("Restricted record", "RESTRICTED"),
            )
        ):
            _, profile = make_student(
                f"REG-90-{index}", self.programme, self.year,
                username=f"owner-90-{index}",
            )
            Project.objects.create(
                student=profile,
                supervisor=self.supervisor,
                title=title,
                abstract="x",
                academic_year=self.year,
                research_field=self.field,
                status="PUBLISHED",
                submitted_at="2026-01-05T09:00:00Z",
                published_at="2026-02-01T09:00:00Z",
                access_level=access,
            )

    def test_anonymous_visitor_must_sign_in(self):
        response = self.client.get("/repository/published/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.headers["Location"])

    def test_signed_in_user_sees_public_and_internal_records(self):
        self.client.force_login(self.reader)
        response = self.client.get("/repository/published/")

        self.assertContains(response, "Open to the university")
        self.assertContains(response, "Internal only")
        self.assertNotContains(response, "Restricted record")

    def test_unpublished_records_are_never_listed(self):
        _, profile = make_student("REG-90-D", self.programme, self.year, username="owner-draft")
        Project.objects.create(
            student=profile,
            supervisor=self.supervisor,
            title="Still a draft",
            abstract="x",
            academic_year=self.year,
            research_field=self.field,
            status="DRAFT",
        )

        self.client.force_login(self.reader)
        response = self.client.get("/repository/published/")
        self.assertNotContains(response, "Still a draft")


@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class SearchAndDiscoveryTests(TestCase):
    """Search filters, access rules and protected document downloads."""

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def setUp(self):
        (
            self.faculty,
            self.department,
            self.programme,
            self.year,
            self.field,
        ) = build_world()
        self.supervisor = make_supervisor("STAFF-95", self.department)
        self.reader = User.objects.create_user(username="reader-95", password="x")

        self.public_record = self.publish("Irrigation scheduling for maize", "PUBLIC", "BSC/095/1")
        self.internal_record = self.publish("Soil carbon under tillage", "INTERNAL", "BSC/095/2")
        self.restricted_record = self.publish("Groundwater recharge mapping", "RESTRICTED", "BSC/095/3")

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def publish(self, title, access, registration):
        user, profile = make_student(registration, self.programme, self.year)
        project = Project.objects.create(
            student=profile,
            supervisor=self.supervisor,
            title=title,
            abstract="An abstract about " + title.lower(),
            academic_year=self.year,
            research_field=self.field,
            status="PUBLISHED",
            submitted_at="2026-01-05T09:00:00Z",
            published_at="2026-02-01T09:00:00Z",
            access_level=access,
        )
        project.keywords.add(Keyword.objects.get_or_create(name=f"kw-{access.lower()}")[0])
        document = ProjectDocument(
            project=project,
            file=SimpleUploadedFile("thesis.pdf", b"%PDF-1.4 test"),
            uploaded_by=user,
        )
        document.full_clean()
        document.save()
        return project

    def signed_in(self):
        self.client.force_login(self.reader)
        return self.client

    def test_search_requires_sign_in(self):
        response = self.client.get("/repository/")
        self.assertEqual(response.status_code, 302)

    def test_search_by_title(self):
        response = self.signed_in().get("/repository/", {"q": "irrigation"})
        self.assertContains(response, "Irrigation scheduling for maize")
        self.assertNotContains(response, "Groundwater recharge mapping")

    def test_search_by_student_registration(self):
        response = self.signed_in().get("/repository/", {"student": "BSC/095/1"})
        self.assertContains(response, "Irrigation scheduling for maize")
        self.assertNotContains(response, "Soil carbon under tillage")

    def test_filter_by_department(self):
        response = self.signed_in().get("/repository/", {"department": self.department.pk})
        self.assertContains(response, "Irrigation scheduling for maize")

    def test_filter_by_academic_year(self):
        response = self.signed_in().get("/repository/", {"academic_year": self.year.pk})
        self.assertContains(response, "Irrigation scheduling for maize")

    def test_filter_by_research_field(self):
        response = self.signed_in().get("/repository/", {"research_field": self.field.pk})
        self.assertContains(response, "Irrigation scheduling for maize")

    def test_filter_by_keyword(self):
        response = self.signed_in().get("/repository/", {"keyword": "kw-public"})
        self.assertContains(response, "Irrigation scheduling for maize")
        self.assertNotContains(response, "Soil carbon under tillage")

    def test_signed_in_search_hides_restricted(self):
        response = self.signed_in().get("/repository/")
        self.assertContains(response, "Irrigation scheduling for maize")
        self.assertContains(response, "Soil carbon under tillage")
        self.assertNotContains(response, "Groundwater recharge mapping")

    def test_public_record_page_is_open_to_members(self):
        response = self.signed_in().get(f"/repository/records/{self.public_record.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Irrigation scheduling for maize")

    def test_restricted_record_is_hidden_from_an_ordinary_user(self):
        response = self.signed_in().get(f"/repository/records/{self.restricted_record.pk}/")
        self.assertEqual(response.status_code, 404)

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_restricted_record_is_visible_to_a_librarian(self):
        user = User.objects.create_user(username="lib-reader", password="x", role="LIBRARIAN")
        StaffProfile.objects.create(
            user=user, staff_number="LIB-READ", staff_type="LIBRARIAN",
            department=self.department,
        )
        self.client.force_login(user)
        response = self.client.get(f"/repository/records/{self.restricted_record.pk}/")
        self.assertEqual(response.status_code, 200)

    def test_document_download_respects_access(self):
        self.signed_in()
        public_document = self.public_record.documents.first()
        restricted_document = self.restricted_record.documents.first()

        allowed = self.client.get(f"/repository/documents/{public_document.pk}/")
        self.assertEqual(allowed.status_code, 200)

        denied = self.client.get(f"/repository/documents/{restricted_document.pk}/")
        self.assertEqual(denied.status_code, 404)

    def test_unpublished_records_are_not_searchable(self):
        _, profile = make_student("BSC/095/9", self.programme, self.year)
        Project.objects.create(
            student=profile, supervisor=self.supervisor,
            title="Unpublished irrigation draft",
            abstract="x", academic_year=self.year, research_field=self.field,
            status="DRAFT",
        )
        response = self.signed_in().get("/repository/", {"q": "unpublished irrigation"})
        self.assertNotContains(response, "Unpublished irrigation draft")


class SimilarityTests(TestCase):
    """Similarity warnings when a student describes a new project."""

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def setUp(self):
        (
            self.faculty,
            self.department,
            self.programme,
            self.year,
            self.field,
        ) = build_world()
        self.supervisor = make_supervisor("STAFF-96", self.department)
        self.user, self.student = make_student("BSC/096/1", self.programme, self.year)

        Project.objects.create(
            student=make_student("BSC/096/2", self.programme, self.year)[1],
            supervisor=self.supervisor,
            title="Irrigation scheduling for maize production",
            abstract="x",
            academic_year=self.year,
            research_field=self.field,
            status="PUBLISHED",
            submitted_at="2026-01-05T09:00:00Z",
            published_at="2026-02-01T09:00:00Z",
            access_level="PUBLIC",
        )

    def test_near_identical_title_is_flagged(self):
        from .similarity import similar_projects

        project = Project.objects.create(
            student=self.student,
            supervisor=self.supervisor,
            title="Irrigation scheduling for maize production",
            abstract="x",
            academic_year=self.year,
            research_field=self.field,
        )
        matches = similar_projects(project)
        self.assertTrue(matches)
        self.assertGreaterEqual(matches[0][1], 0.8)

    def test_unrelated_title_is_not_flagged(self):
        from .similarity import similar_projects

        project = Project.objects.create(
            student=self.student,
            supervisor=self.supervisor,
            title="Veterinary vaccine cold chain logistics",
            abstract="x",
            academic_year=self.year,
            research_field=self.field,
        )
        self.assertEqual(similar_projects(project), [])

    def test_student_page_shows_the_warning(self):
        self.client.force_login(self.user)
        self.client.post(
            "/repository/project/",
            {
                "title": "Irrigation scheduling for maize production",
                "abstract": "An abstract.",
                "academic_year": self.year.pk,
                "supervisor": self.supervisor.pk,
                "research_field": "Agronomy",
                "keywords": "",
            },
        )
        response = self.client.get("/repository/project/")
        self.assertContains(response, "Possible overlap with published research")

class EligibilityTests(TestCase):
    """A special project is submitted in the third or fourth year."""

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def setUp(self):
        (
            self.faculty,
            self.department,
            self.programme,
            self.year,
            self.field,
        ) = build_world()

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def student_in_year(self, year_of_study, registration):
        user, profile = make_student(registration, self.programme, self.year)
        profile.year_of_study = year_of_study
        profile.save()
        return user, profile

    def test_first_year_student_cannot_open_the_project_page(self):
        user, _ = self.student_in_year(1, "BSC/EL/1")
        self.client.force_login(user)

        response = self.client.get("/repository/project/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Project submission opens in third year")

    def test_second_year_student_cannot_submit(self):
        user, _ = self.student_in_year(2, "BSC/EL/2")
        self.client.force_login(user)

        response = self.client.post("/repository/project/submit/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "third year")

    def test_third_year_student_sees_the_form(self):
        user, _ = self.student_in_year(3, "BSC/EL/3")
        self.client.force_login(user)

        response = self.client.get("/repository/project/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Save details")


class NotificationTests(TestCase):
    """System notifications: created on decisions, counted, readable."""

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def setUp(self):
        (
            self.faculty,
            self.department,
            self.programme,
            self.year,
            self.field,
        ) = build_world()
        self.student_user, self.student = make_student(
            "BSC/NF/1", self.programme, self.year
        )
        self.supervisor = make_supervisor("STAFF-NF", self.department)
        self.project = Project.objects.create(
            student=self.student,
            supervisor=self.supervisor,
            title="Notification project",
            abstract="x",
            academic_year=self.year,
            research_field=self.field,
            status="SUBMITTED",
            submitted_at="2026-01-05T09:00:00Z",
        )

    def decide(self):
        self.client.force_login(self.supervisor.user)
        return self.client.post(
            f"/repository/reviews/{self.project.pk}/",
            {"decision": "REVISION_REQUIRED", "comment": "Please expand the method section."},
        )

    def test_a_decision_notifies_the_student(self):
        from apps.notifications.models import Notification

        self.decide()

        notification = Notification.objects.get(recipient=self.student_user)
        self.assertIn("Revision required", notification.title)
        self.assertIn("method section", notification.message)
        self.assertFalse(notification.is_read)

    def test_the_unread_count_appears_on_the_dashboard(self):
        self.decide()
        self.client.force_login(self.student_user)

        response = self.client.get("/dashboard/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "1 unread notification")

    def test_marking_all_read_clears_the_badge(self):
        from apps.notifications.models import Notification

        self.decide()
        self.client.force_login(self.student_user)

        self.client.post("/notifications/read-all/")

        self.assertTrue(
            Notification.objects.filter(recipient=self.student_user, read_at__isnull=True).count() == 0
        )

    def test_notifications_require_sign_in(self):
        response = self.client.get("/notifications/")
        self.assertEqual(response.status_code, 302)


class DashboardTests(TestCase):
    """Every role gets the same shell, with different content."""

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def setUp(self):
        (
            self.faculty,
            self.department,
            self.programme,
            self.year,
            self.field,
        ) = build_world()
        self.supervisor = make_supervisor("STAFF-DB-TEST", self.department)

    def test_dashboard_requires_sign_in(self):
        response = self.client.get("/dashboard/")
        self.assertEqual(response.status_code, 302)

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_student_dashboard_renders(self):
        user, _ = make_student("BSC/DB/1", self.programme, self.year)
        self.client.force_login(user)

        response = self.client.get("/dashboard/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Welcome back")
        self.assertContains(response, "Recent research in the repository")

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_supervisor_dashboard_renders(self):
        staff = make_supervisor("STAFF-DB", self.department)
        self.client.force_login(staff.user)

        response = self.client.get("/dashboard/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Awaiting your decision")

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_librarian_dashboard_renders(self):
        user = User.objects.create_user(username="lib-db", password="x", role="LIBRARIAN")
        StaffProfile.objects.create(
            user=user, staff_number="LIB-DB", staff_type="LIBRARIAN",
            department=self.department,
        )
        self.client.force_login(user)

        response = self.client.get("/dashboard/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Awaiting cataloguing")

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_administrator_dashboard_renders(self):
        user = User.objects.create_user(
            username="admin-db", password="x", role="ADMINISTRATOR", is_staff=True
        )
        self.client.force_login(user)

        response = self.client.get("/dashboard/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Projects by status")

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_my_submissions_lists_the_project_and_decisions(self):
        user, student = make_student("BSC/DB/2", self.programme, self.year)
        Project.objects.create(
            student=student, supervisor=self.supervisor,
            title="My submitted project", abstract="x",
            academic_year=self.year, research_field=self.field,
            status="REVISION_REQUIRED", submitted_at="2026-01-05T09:00:00Z",
        )
        self.client.force_login(user)

        response = self.client.get("/dashboard/submissions/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "My submitted project")
        self.assertContains(response, "revise the project and submit again")

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_profile_page_and_update(self):
        user, student = make_student("BSC/DB/3", self.programme, self.year)
        self.client.force_login(user)

        page = self.client.get("/dashboard/profile/")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "BSC/DB/3")

        response = self.client.post(
            "/dashboard/profile/edit/",
            {
                "first_name": "Updated",
                "last_name": "Name",
                "email": "updated@example.mw",
                "phone": "0999000111",
            },
        )

        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        student.refresh_from_db()
        self.assertEqual(user.first_name, "Updated")
        self.assertEqual(student.phone, "0999000111")
