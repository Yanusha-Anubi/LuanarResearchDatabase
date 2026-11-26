"""Tests for accounts: the custom user model, role groups and registration."""

from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings

from apps.academics.models import (
    AcademicYear,
    Department,
    Faculty,
    Programme,
    StaffProfile,
)

User = get_user_model()

FAST_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def build_academic_structure():
    faculty = Faculty.objects.create(name="Faculty of Agriculture", code="FA")
    department = Department.objects.create(faculty=faculty, name="Crop Science", code="CS")
    programme = Programme.objects.create(
        department=department,
        name="BSc Agriculture",
        code="BSAG",
        level=Programme.Level.DEGREE,
        duration_years=4,
    )
    year = AcademicYear.objects.create(
        label="2025/2026",
        start_date="2025-08-01",
        end_date="2026-07-31",
        is_current=True,
    )
    return faculty, department, programme, year


class UserModelTests(TestCase):
    def test_custom_user_model_is_active(self):
        self.assertEqual(User._meta.label, "accounts.User")
        self.assertEqual(User._meta.db_table, "accounts_user")


    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_role_defaults_to_student(self):
        user = User.objects.create_user(username="u-default", password="x")
        self.assertEqual(user.role, "STUDENT")

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_str_contains_name_and_role(self):
        user = User.objects.create_user(
            username="u-str", password="x", first_name="Ann", last_name="Banda"
        )
        self.assertEqual(str(user), "Ann Banda (Student)")


class RoleGroupSyncTests(TestCase):
    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_new_user_joins_the_role_group(self):
        user = User.objects.create_user(username="u-lect", password="x", role="LECTURER")
        self.assertEqual(list(user.groups.values_list("name", flat=True)), ["Lecturers"])

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_changing_role_moves_the_user(self):
        user = User.objects.create_user(username="u-move", password="x", role="LECTURER")
        user.role = "LIBRARIAN"
        user.save()
        self.assertEqual(list(user.groups.values_list("name", flat=True)), ["Librarians"])


class RegistrationTests(TestCase):
    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def setUp(self):
        self.faculty, self.department, self.programme, self.year = build_academic_structure()

    def payload(self, **overrides):
        data = {
            "first_name": "New",
            "last_name": "Student",
            "email": "new.student@example.mw",
            "registration_number": "BSC/2025/001",
            "programme": self.programme.pk,
            "admission_year": self.year.pk,
            "year_of_study": 1,
            "password1": "LuanarTest2026!x",
            "password2": "LuanarTest2026!x",
        }
        data.update(overrides)
        return data

    def test_registration_creates_user_profile_and_group(self):
        response = self.client.post("/accounts/register/", self.payload())
        self.assertEqual(response.status_code, 302)

        user = User.objects.get(username="BSC/2025/001")
        self.assertEqual(user.role, "STUDENT")
        self.assertEqual(user.student_profile.registration_number, "BSC/2025/001")
        self.assertEqual(user.student_profile.programme, self.programme)
        self.assertEqual(list(user.groups.values_list("name", flat=True)), ["Students"])
        self.assertTrue(user.check_password("LuanarTest2026!x"))

    def test_duplicate_registration_number_is_rejected(self):
        User.objects.create_user(username="BSC/2025/001", password="x")
        response = self.client.post("/accounts/register/", self.payload())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already exists")

    def test_mismatched_passwords_are_rejected(self):
        response = self.client.post(
            "/accounts/register/", self.payload(password2="SomethingElse2026!y")
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "do not match")
        self.assertFalse(User.objects.filter(username="BSC/2025/001").exists())

    def test_registration_is_atomic(self):
        """A failure must not leave an account without its profile."""
        response = self.client.post("/accounts/register/", self.payload(programme=""))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="BSC/2025/001").exists())


class StaffProfileValidationTests(TestCase):
    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_staff_type_must_match_user_role(self):
        user = User.objects.create_user(username="u-mix", password="x", role="LECTURER")
        profile = StaffProfile(user=user, staff_number="S-1", staff_type="LIBRARIAN")
        with self.assertRaises(ValidationError):
            profile.full_clean()


class AuthenticationTests(TestCase):
    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_login_page_renders(self):
        response = self.client.get("/accounts/login/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "auth-card")

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_login_with_valid_credentials(self):
        User.objects.create_user(username="signin", password="LuanarTest2026!x")
        response = self.client.post(
            "/accounts/login/", {"username": "signin", "password": "LuanarTest2026!x"}
        )
        self.assertEqual(response.status_code, 302)

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_login_with_invalid_credentials(self):
        User.objects.create_user(username="signin2", password="LuanarTest2026!x")
        response = self.client.post(
            "/accounts/login/", {"username": "signin2", "password": "wrong"}
        )
        # the page is redisplayed, not a redirect, and the form is still there
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="password"')

    def test_anonymous_user_is_redirected_from_admin(self):
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 302)


class RolePermissionCommandTests(TestCase):
    """The setup_role_permissions command must assign the declared permissions."""

    def test_command_assigns_permissions_to_every_group(self):
        from django.core.management import call_command

        call_command("setup_role_permissions", stdout=StringIO())

        for group_name in (
            "Students",
            "Lecturers",
            "Librarians",
            "Department staff",
            "Administrators",
        ):
            group = Group.objects.get(name=group_name)
            self.assertGreater(
                group.permissions.count(), 0, msg=f"{group_name} has no permissions"
            )

        self.assertFalse(
            Group.objects.get(name="Students").permissions.filter(
                codename__startswith="delete_"
            ).exists(),
            msg="students must not hold delete permissions",
        )

class RoleLoginTests(TestCase):
    def setUp(self):
        self.student = get_user_model().objects.create_user(
            username="STUDENT-001",
            password="RoleLoginPass123!",
            role="STUDENT",
        )
        self.staff = get_user_model().objects.create_user(
            username="STAFF-001",
            password="RoleLoginPass123!",
            role="LECTURER",
        )

    def test_student_can_login_from_student_section(self):
        response = self.client.post(
            "/accounts/login/student/",
            {"username": "STUDENT-001", "password": "RoleLoginPass123!"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.student.pk)

    def test_student_is_denied_from_staff_section(self):
        response = self.client.post(
            "/accounts/login/staff/",
            {"username": "STUDENT-001", "password": "RoleLoginPass123!"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Staff sign-in section")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_staff_can_login_from_staff_section(self):
        response = self.client.post(
            "/accounts/login/staff/",
            {"username": "STAFF-001", "password": "RoleLoginPass123!"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.staff.pk)

    def test_staff_is_denied_from_student_section(self):
        response = self.client.post(
            "/accounts/login/student/",
            {"username": "STAFF-001", "password": "RoleLoginPass123!"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Student sign-in section")
        self.assertNotIn("_auth_user_id", self.client.session)


class RegistrationHeadingTests(TestCase):
    """The registration page names its audience correctly."""

    def test_student_registration_page_heading(self):
        response = self.client.get("/accounts/register/")
        self.assertContains(response, "Student registration")

    def test_staff_registration_page_shows_the_staff_heading(self):
        response = self.client.get("/accounts/register/?role=staff")
        self.assertContains(response, "Staff registration")
        self.assertContains(response, "not created here")

    def test_staff_registration_page_has_no_student_form(self):
        response = self.client.get("/accounts/register/?role=staff")
        self.assertNotContains(response, 'name="registration_number"')
        self.assertNotContains(response, "Create account")
