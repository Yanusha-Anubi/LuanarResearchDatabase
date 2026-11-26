"""Tests for the academic structure and the database constraints."""

from datetime import date

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings

from .models import AcademicYear, Department, Faculty, Programme, StaffProfile

User = get_user_model()

FAST_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


class AcademicYearTests(TestCase):
    def test_only_one_current_year_is_allowed(self):
        AcademicYear.objects.create(
            label="2025/2026", start_date=date(2025, 8, 1), end_date=date(2026, 7, 31),
            is_current=True,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AcademicYear.objects.create(
                    label="2026/2027", start_date=date(2026, 8, 1),
                    end_date=date(2027, 7, 31), is_current=True,
                )

    def test_several_non_current_years_are_allowed(self):
        AcademicYear.objects.create(
            label="2023/2024", start_date=date(2023, 8, 1), end_date=date(2024, 7, 31)
        )
        AcademicYear.objects.create(
            label="2024/2025", start_date=date(2024, 8, 1), end_date=date(2025, 7, 31)
        )
        self.assertEqual(AcademicYear.objects.count(), 2)

    def test_end_date_must_follow_start_date(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AcademicYear.objects.create(
                    label="2030/2031", start_date=date(2030, 8, 1), end_date=date(2029, 7, 31)
                )


class StructureTests(TestCase):
    def test_department_code_is_unique_within_a_faculty(self):
        first = Faculty.objects.create(name="Faculty One", code="F1")
        second = Faculty.objects.create(name="Faculty Two", code="F2")

        Department.objects.create(faculty=first, name="Department A", code="D1")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Department.objects.create(faculty=first, name="Department B", code="D1")

        # the same code under a different faculty is fine
        Department.objects.create(faculty=second, name="Department C", code="D1")
        self.assertEqual(Department.objects.count(), 2)

    def test_programme_code_is_unique_within_a_department(self):
        faculty = Faculty.objects.create(name="Faculty", code="F")
        department = Department.objects.create(faculty=faculty, name="Dept", code="D")
        Programme.objects.create(
            department=department, name="Programme A", code="P1", level="DEGREE"
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Programme.objects.create(
                    department=department, name="Programme B", code="P1", level="DEGREE"
                )

    def test_faculty_str_combines_code_and_name(self):
        faculty = Faculty.objects.create(name="Faculty of Agriculture", code="FA")
        self.assertEqual(str(faculty), "FA - Faculty of Agriculture")


class StaffProfileConstraintTests(TestCase):
    def setUp(self):
        self.faculty = Faculty.objects.create(name="Faculty", code="F")
        self.department = Department.objects.create(faculty=self.faculty, name="Dept", code="D")

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_librarian_cannot_be_granted_supervision(self):
        user = User.objects.create_user(username="lib1", password="x", role="LIBRARIAN")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                StaffProfile.objects.create(
                    user=user, staff_number="L-1", staff_type="LIBRARIAN", can_supervise=True
                )

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_lecturer_can_be_granted_supervision(self):
        user = User.objects.create_user(username="lec1", password="x", role="LECTURER")
        profile = StaffProfile.objects.create(
            user=user, staff_number="L-2", staff_type="LECTURER", can_supervise=True
        )
        self.assertTrue(profile.can_supervise)

    @override_settings(PASSWORD_HASHERS=FAST_HASHERS)
    def test_second_profile_for_one_user_is_rejected(self):
        user = User.objects.create_user(username="lec2", password="x", role="LECTURER")
        StaffProfile.objects.create(user=user, staff_number="L-3", staff_type="LECTURER")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                StaffProfile.objects.create(
                    user=user, staff_number="L-4", staff_type="LECTURER"
                )
