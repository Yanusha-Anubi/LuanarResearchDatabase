"""Accounts: the single identity and authentication model for the LUANAR RDMS.

``User`` is the project's ``AUTH_USER_MODEL``. It answers two questions only:
*who is this person* (identity) and *how do they log in* (authentication).

Role-specific data - registration numbers, programmes, staff numbers,
departments - belongs in profile models that reference this one. Keeping that
split is what lets a student and a librarian share one account foundation
without one table carrying everybody's fields.
"""

from django.contrib.auth.models import AbstractUser
from django.db import models


class UserRole(models.TextChoices):
    """The primary category an account belongs to.

    ``role`` answers "which area of the system is this person in?" - it drives
    routing and business rules. It is deliberately *not* the access-control
    mechanism: permissions are granted through Django groups.

    Note that 'supervisor' is not a role. A supervisor is a staff member who
    holds supervision rights, so it is modelled as a capability on the staff
    profile. A lecturer who supervises therefore keeps the LECTURER role.
    """

    STUDENT = "STUDENT", "Student"
    LECTURER = "LECTURER", "Lecturer"
    LIBRARIAN = "LIBRARIAN", "Librarian"
    DEPARTMENT_STAFF = "DEPARTMENT_STAFF", "Department staff"
    ADMINISTRATOR = "ADMINISTRATOR", "Administrator"


class User(AbstractUser):
    """Central account model for the LUANAR Research Data Management System.

    Inherits from ``AbstractUser``, so username, password hashing, email,
    names, ``is_active``, ``is_staff``, ``is_superuser``, groups and
    user_permissions all behave exactly as in stock Django. ``username`` is
    the institutional identifier: the registration number for students, the
    staff number for staff.
    """

    role = models.CharField(
        max_length=32,
        choices=UserRole.choices,
        default=UserRole.STUDENT,
        db_index=True,
        help_text="Primary category of this account.",
    )

    class Meta:
        verbose_name = "user"
        verbose_name_plural = "users"

    def __str__(self):
        name = self.get_full_name() or self.username
        return f"{name} ({self.get_role_display()})"


# The single mapping between a role and the Django group that carries its
# permissions. Role drives routing and business rules; the group carries
# access. Keeping the mapping here stops the two from drifting apart.
ROLE_GROUP_MAP = {
    UserRole.STUDENT: "Students",
    UserRole.LECTURER: "Lecturers",
    UserRole.LIBRARIAN: "Librarians",
    UserRole.DEPARTMENT_STAFF: "Department staff",
    UserRole.ADMINISTRATOR: "Administrators",
}
