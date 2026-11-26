"""One place that decides who may read a project record."""

from .models import Project


MIN_YEAR_OF_STUDY = 3


def may_submit_project(student_profile):
    """Only third and fourth year students submit a special project."""
    return student_profile is not None and student_profile.year_of_study >= MIN_YEAR_OF_STUDY


def staff_profile(user):
    return getattr(user, "staff_profile", None) if user.is_authenticated else None


def is_librarian(user):
    profile = staff_profile(user)
    return bool(profile and profile.is_librarian)


def can_read_project(user, project):
    """True when this user may see the record and its documents."""
    if project.status == Project.Status.PUBLISHED:
        if project.access_level == Project.AccessLevel.PUBLIC:
            return True
        if project.access_level == Project.AccessLevel.INTERNAL:
            return user.is_authenticated
        # restricted: the library and system administrators only
        return is_librarian(user) or user.is_staff

    # Not published: only the people involved in the workflow.
    if user.is_authenticated:
        profile = getattr(user, "student_profile", None)
        if profile is not None and profile.pk == project.student_id:
            return True

        staff = staff_profile(user)
        if staff is not None:
            if project.supervisor_id == staff.pk:
                return True
            if staff.is_librarian:
                return True

    return user.is_staff
