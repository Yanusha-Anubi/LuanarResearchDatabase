"""Dashboards, submission progress and profile pages."""

import csv

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import redirect, render

from apps.repository.models import Project, ProjectDocument

from .forms import AccountForm, StaffProfileForm, StudentProfileForm


def _visible_projects(user):
    """Published records this user may see, newest first."""
    records = Project.objects.filter(status=Project.Status.PUBLISHED)
    staff = getattr(user, "staff_profile", None)
    if not (staff and staff.is_librarian) and not user.is_staff:
        records = records.exclude(access_level=Project.AccessLevel.RESTRICTED)
    return records.select_related(
        "student__user", "academic_year", "research_field"
    ).prefetch_related("documents").order_by("-published_at")


@login_required
def dashboard(request):
    user = request.user
    student = getattr(user, "student_profile", None)
    staff = getattr(user, "staff_profile", None)
    context = {"recent": _visible_projects(user)[:6]}

    if student is not None:
        context.update(
            {
                "student": student,
                "project": getattr(student, "project", None),
            }
        )
        return render(request, "dashboard/student.html", context)

    if staff is not None and staff.is_librarian:
        context.update(
            {
                "librarian": staff,
                "awaiting": Project.objects.filter(status=Project.Status.APPROVED)
                .select_related("student__user", "research_field")[:10],
                "published_count": Project.objects.filter(
                    status=Project.Status.PUBLISHED
                ).count(),
            }
        )
        return render(request, "dashboard/librarian.html", context)

    if staff is not None:
        context.update(
            {
                "supervisor": staff,
                "awaiting": Project.objects.filter(
                    supervisor=staff, status=Project.Status.SUBMITTED
                ).select_related("student__user")[:10],
            }
        )
        return render(request, "dashboard/supervisor.html", context)

    # An account with neither a student nor a staff profile has no dashboard of
    # its own. Falling through to the administrator view would expose repository
    # totals to somebody who was never granted them.
    if not user.is_staff:
        return render(request, "dashboard/no_profile.html", {})

    context.update(
        {
            "counts": {
                label: Project.objects.filter(status=value).count()
                for value, label in Project.Status.choices
            },
            "users": get_user_model().objects.count(),
            "published": Project.objects.filter(status=Project.Status.PUBLISHED).count(),
        }
    )
    return render(request, "dashboard/admin.html", context)


@login_required
def submissions(request):
    student = getattr(request.user, "student_profile", None)
    if student is None:
        messages.info(request, "Only students have submissions.")
        return redirect("reporting:dashboard")

    project = getattr(student, "project", None)
    reviews = project.reviews.select_related("reviewer__user") if project else []

    return render(
        request,
        "dashboard/submissions.html",
        {"student": student, "project": project, "reviews": reviews},
    )


def _profile_context(user):
    student = getattr(user, "student_profile", None)
    staff = getattr(user, "staff_profile", None)
    return {
        "student": student,
        "staff": staff,
        "supervisor": staff if staff and staff.can_supervise else None,
        "librarian": staff if staff and staff.is_librarian else None,
    }


@login_required
def profile(request):
    return render(request, "dashboard/profile.html", _profile_context(request.user))


@login_required
def profile_edit(request):
    user = request.user
    student = getattr(user, "student_profile", None)
    staff = getattr(user, "staff_profile", None)

    account_form = AccountForm(request.POST or None, instance=user)

    if student is not None:
        profile_form = StudentProfileForm(request.POST or None, instance=student)
    elif staff is not None:
        profile_form = StaffProfileForm(request.POST or None, instance=staff)
    else:
        profile_form = None

    if request.method == "POST":
        valid = account_form.is_valid()
        if profile_form is not None:
            valid = profile_form.is_valid() and valid

        if valid:
            account_form.save()
            if profile_form is not None:
                profile_form.save()
            messages.success(request, "Your profile has been updated.")
            return redirect("reporting:profile")

    context = _profile_context(user)
    context.update({"account_form": account_form, "profile_form": profile_form})
    return render(request, "dashboard/profile_edit.html", context)


# --------------------------------------------------------------- reporting

def can_view_reports(user):
    """Only the library and system administrators see institution-wide figures."""
    if not user.is_authenticated:
        return False
    staff = getattr(user, "staff_profile", None)
    return bool(user.is_staff or (staff and staff.is_librarian))


def _statistics():
    projects = Project.objects.all()

    by_status = {
        label: projects.filter(status=value).count()
        for value, label in Project.Status.choices
    }

    by_department = (
        projects.values("student__programme__department__name")
        .annotate(
            total=Count("id"),
            published=Count("id", filter=Q(status=Project.Status.PUBLISHED)),
        )
        .order_by("student__programme__department__name")
    )

    by_year = (
        projects.values("academic_year__label")
        .annotate(
            total=Count("id"),
            published=Count("id", filter=Q(status=Project.Status.PUBLISHED)),
        )
        .order_by("-academic_year__start_date")
    )

    entered_review = projects.exclude(status=Project.Status.DRAFT).count()
    approved = (
        projects.filter(status=Project.Status.APPROVED).count()
        + projects.filter(status=Project.Status.PUBLISHED).count()
    )
    approval_rate = round(approved * 100 / entered_review) if entered_review else 0

    total_downloads = (
        ProjectDocument.objects.aggregate(total=Sum("download_count"))["total"] or 0
    )
    top_documents = (
        ProjectDocument.objects.select_related("project")
        .order_by("-download_count", "project__title")[:10]
    )

    return {
        "by_status": by_status,
        "by_department": by_department,
        "by_year": by_year,
        "total_projects": projects.count(),
        "published": projects.filter(status=Project.Status.PUBLISHED).count(),
        "awaiting_review": projects.filter(status=Project.Status.SUBMITTED).count(),
        "awaiting_catalogue": projects.filter(status=Project.Status.APPROVED).count(),
        "approval_rate": approval_rate,
        "total_downloads": total_downloads,
        "top_documents": top_documents,
    }


@login_required
def reports(request):
    if not can_view_reports(request.user):
        raise PermissionDenied("Statistics are available to the library and administrators.")

    staff = getattr(request.user, "staff_profile", None)
    context = _statistics()
    context["librarian"] = staff if staff and staff.is_librarian else None
    return render(request, "reporting/reports.html", context)


@login_required
def export_csv(request):
    """Every project as a spreadsheet-friendly file."""
    if not can_view_reports(request.user):
        raise PermissionDenied("Only the library and administrators may export.")

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="luanar-projects.csv"'

    writer = csv.writer(response)
    writer.writerow(
        [
            "Title",
            "Student",
            "Registration",
            "Department",
            "Programme",
            "Academic year",
            "Research field",
            "Supervisor",
            "Status",
            "Access level",
            "Submitted",
            "Published",
            "Downloads",
        ]
    )

    records = (
        Project.objects.select_related(
            "student__user",
            "student__programme__department",
            "academic_year",
            "research_field",
            "supervisor__user",
        )
        .prefetch_related("documents")
        .order_by("-created_at")
    )

    for project in records:
        downloads = sum(document.download_count for document in project.documents.all())
        writer.writerow(
            [
                project.title,
                project.student_name,
                project.student.registration_number,
                project.department.name if project.department else "",
                str(project.student.programme),
                project.academic_year.label,
                str(project.research_field),
                str(project.supervisor) if project.supervisor else "",
                project.get_status_display(),
                project.get_access_level_display(),
                project.submitted_at.date().isoformat() if project.submitted_at else "",
                project.published_at.date().isoformat() if project.published_at else "",
                downloads,
            ]
        )

    return response
