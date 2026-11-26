"""Student, supervisor and librarian views for the research repository."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import F, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .access import can_read_project, may_submit_project, staff_profile
from .forms import (
    CatalogueDecisionForm,
    ProjectDocumentForm,
    ProjectForm,
    ReviewForm,
    SearchForm,
)
from .models import Keyword, Project, ProjectReview, ResearchField
from .similarity import similar_projects


def student_profile_or_deny(request):
    """Return the caller's student profile, or refuse the request."""
    profile = getattr(request.user, "student_profile", None)
    if profile is None:
        raise PermissionDenied("Only students can submit a research project.")
    return profile


def staff_profile_or_deny(request):
    """Return the caller's staff profile, or refuse the request."""
    profile = getattr(request.user, "staff_profile", None)
    if profile is None:
        raise PermissionDenied("Only members of staff can review projects.")
    return profile


def librarian_or_deny(request):
    """Only a librarian may catalogue and publish."""
    profile = staff_profile_or_deny(request)
    if not profile.is_librarian:
        raise PermissionDenied("Only a librarian can catalogue and publish records.")
    return profile


@login_required
def project_edit(request):
    """Create or update the signed-in student's own project."""
    profile = student_profile_or_deny(request)
    if not may_submit_project(profile):
        return render(request, "repository/eligibility.html", {"profile": profile})
    project = getattr(profile, "project", None)

    if project is not None and not project.is_editable:
        if request.method == "POST":
            messages.error(
                request,
                "This project is under review and can no longer be edited. "
                "Wait for the decision.",
            )
            return redirect("repository:project_edit")

        return render(
            request,
            "repository/project_form.html",
            {"form": None, "project": project},
        )

    if request.method == "POST":
        form = ProjectForm(request.POST, instance=project, student=profile)
        if form.is_valid():
            form.save()
            messages.success(request, "Project details saved.")
            return redirect("repository:project_edit")
    else:
        form = ProjectForm(instance=project, student=profile)

    return render(
        request,
        "repository/project_form.html",
        {
            "form": form,
            "project": project,
            "research_fields": ResearchField.objects.values_list("name", flat=True),
            "keywords": Keyword.objects.values_list("name", flat=True),
            "similar": similar_projects(project) if project is not None else [],
        },
    )


@login_required
def project_submit(request):
    """Send a project on to whoever is waiting for it next."""
    if request.method != "POST":
        return redirect("repository:project_edit")

    profile = student_profile_or_deny(request)
    if not may_submit_project(profile):
        return render(request, "repository/eligibility.html", {"profile": profile})
    project = getattr(profile, "project", None)

    if project is None:
        messages.error(request, "Describe your project first.")
        return redirect("repository:project_edit")

    if not project.is_editable:
        messages.error(request, "This project has already been submitted.")
        return redirect("repository:project_edit")

    if (
        project.supervisor_id is None
        or not project.supervisor.can_supervise
        or not project.supervisor.user.is_active
    ):
        messages.error(
            request,
            "Choose and save an active, eligible supervisor before submitting your project.",
        )
        return redirect("repository:project_edit")

    if not project.documents.exists():
        messages.error(request, "Upload the project document before submitting.")
        return redirect("repository:document_upload")

    # Metadata returned by the library goes back to the library, not to the
    # supervisor: the academic content was already approved.
    if project.status == Project.Status.METADATA_REVISION:
        project.status = Project.Status.APPROVED
        project.save()
        messages.success(request, "Metadata corrected and returned to the library.")
        return redirect("repository:project_edit")

    project.status = Project.Status.SUBMITTED
    if project.submitted_at is None:
        project.submitted_at = timezone.now()
    project.save()
    messages.success(request, "Project submitted to your supervisor.")
    return redirect("repository:project_edit")


@login_required
def document_upload(request):
    """Upload a document against the signed-in student's own project."""
    profile = student_profile_or_deny(request)
    if not may_submit_project(profile):
        return render(request, "repository/eligibility.html", {"profile": profile})
    project = getattr(profile, "project", None)

    if project is None:
        messages.info(request, "Describe your project first, then upload the document.")
        return redirect("repository:project_edit")

    if not project.is_editable:
        messages.error(request, "This project is under review; documents are locked.")
        return redirect("repository:project_edit")

    if request.method == "POST":
        form = ProjectDocumentForm(request.POST, request.FILES)
        if form.is_valid():
            document = form.save(commit=False)
            document.project = project
            document.uploaded_by = request.user
            document.save()
            messages.success(request, "Document uploaded.")
            return redirect("repository:document_upload")
    else:
        form = ProjectDocumentForm()

    return render(
        request,
        "repository/document_form.html",
        {"form": form, "project": project, "documents": project.documents.all()},
    )


@login_required
def review_queue(request):
    """The supervisor's own workload."""
    staff = staff_profile_or_deny(request)

    awaiting = (
        Project.objects.filter(supervisor=staff, status=Project.Status.SUBMITTED)
        .select_related("student__user", "academic_year", "research_field")
        .order_by("submitted_at")
    )
    decided = (
        Project.objects.filter(supervisor=staff)
        .exclude(status=Project.Status.SUBMITTED)
        .select_related("student__user", "academic_year")
        .order_by("-updated_at")[:20]
    )

    return render(
        request,
        "repository/review_queue.html",
        {"awaiting": awaiting, "decided": decided, "staff": staff},
    )


@login_required
def review_detail(request, pk):
    """Read one submission and record a decision."""
    staff = staff_profile_or_deny(request)
    project = get_object_or_404(
        Project.objects.select_related("student__user", "academic_year"),
        pk=pk,
        supervisor=staff,
    )

    if request.method == "POST":
        if not project.is_under_review:
            messages.error(request, "This project is not awaiting a decision.")
            return redirect("repository:review_detail", pk=project.pk)

        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.project = project
            review.reviewer = staff
            review.previous_status = project.status
            review.new_status = review.decision
            review.save()

            project.status = review.new_status
            project.save()

            from apps.notifications.services import notify
            from apps.notifications.models import Notification

            notify(
                recipient=project.student.user,
                title=f"Supervisor decision: {review.get_decision_display()}",
                message=(
                    f"{review.get_decision_display()}: {review.comment}"
                ),
                url="/repository/project/",
                kind=Notification.Kind.DECISION,
            )

            if review.decision == "APPROVED":
                messages.success(request, "Project approved and sent to the library.")
            else:
                messages.success(request, "Returned to the student for revision.")
            return redirect("repository:review_queue")
    else:
        form = ReviewForm()

    return render(
        request,
        "repository/review_detail.html",
        {
            "project": project,
            "form": form,
            "reviews": project.reviews.select_related("reviewer__user"),
            "documents": project.documents.all(),
        },
    )


@login_required
def catalogue_queue(request):
    """The library's workload: approved records, and what is already published."""
    librarian_or_deny(request)

    awaiting = (
        Project.objects.filter(status=Project.Status.APPROVED)
        .select_related("student__user", "academic_year", "research_field", "supervisor")
        .order_by("updated_at")
    )
    published = (
        Project.objects.filter(status=Project.Status.PUBLISHED)
        .select_related("student__user", "academic_year")
        .order_by("-published_at")[:25]
    )

    return render(
        request,
        "repository/catalogue_queue.html",
        {"awaiting": awaiting, "published": published},
    )


@login_required
def catalogue_detail(request, pk):
    """Verify the metadata, set the access level, and publish or return."""
    librarian = librarian_or_deny(request)

    project = get_object_or_404(
        Project.objects.select_related("student__user", "academic_year"),
        pk=pk,
        status__in=[Project.Status.APPROVED, Project.Status.PUBLISHED],
    )

    if request.method == "POST":
        form = CatalogueDecisionForm(request.POST)
        if form.is_valid():
            action = form.cleaned_data["action"]
            comment = form.cleaned_data["comment"]
            previous = project.status

            if action == CatalogueDecisionForm.ACTION_PUBLISH:
                if previous != Project.Status.APPROVED:
                    messages.error(request, "Only an approved record can be published.")
                    return redirect("repository:catalogue_detail", pk=project.pk)
                project.access_level = form.cleaned_data["access_level"]
                project.status = Project.Status.PUBLISHED
                project.published_at = timezone.now()
                decision = ProjectReview.Decision.PUBLISHED

            elif action == CatalogueDecisionForm.ACTION_RETURN:
                if previous != Project.Status.APPROVED:
                    messages.error(request, "This record is already published.")
                    return redirect("repository:catalogue_detail", pk=project.pk)
                project.status = Project.Status.METADATA_REVISION
                decision = ProjectReview.Decision.METADATA_REVISION

            else:  # withdraw
                if previous != Project.Status.PUBLISHED:
                    messages.error(request, "Only a published record can be withdrawn.")
                    return redirect("repository:catalogue_detail", pk=project.pk)
                project.status = Project.Status.APPROVED
                project.published_at = None
                decision = ProjectReview.Decision.WITHDRAWN

            review = ProjectReview(
                project=project,
                reviewer=librarian,
                decision=decision,
                comment=comment,
                previous_status=previous,
                new_status=project.status,
            )
            project.save()
            review.save()

            from apps.notifications.services import notify
            from apps.notifications.models import Notification

            notify(
                recipient=project.student.user,
                title=f"Catalogue decision: {review.get_decision_display()}",
                message=f"{review.get_decision_display()}: {review.comment}",
                url="/repository/project/",
                kind=Notification.Kind.CATALOGUE,
            )

            messages.success(request, f"Record updated: {project.get_status_display()}.")
            return redirect("repository:catalogue_queue")
    else:
        form = CatalogueDecisionForm(
            initial={"access_level": project.access_level}
        )

    return render(
        request,
        "repository/catalogue_detail.html",
        {
            "project": project,
            "form": form,
            "reviews": project.reviews.select_related("reviewer__user"),
            "documents": project.documents.all(),
        },
    )


def _visible_records(user):
    """Published records this user is allowed to see."""
    records = Project.objects.filter(status=Project.Status.PUBLISHED)
    if not user.is_authenticated:
        records = records.filter(access_level=Project.AccessLevel.PUBLIC)
    else:
        records = records.exclude(access_level=Project.AccessLevel.RESTRICTED)
    return records


@login_required
def search(request):
    """Search the published repository by title, student, department, year,
    field and keyword."""
    form = SearchForm(request.GET or None)
    records = _visible_records(request.user).select_related(
        "student__user", "academic_year", "research_field", "student__programme__department"
    )

    if form.is_valid():
        data = form.cleaned_data

        if data.get("q"):
            text = data["q"]
            records = records.filter(
                Q(title__icontains=text)
                | Q(abstract__icontains=text)
                | Q(student__user__first_name__icontains=text)
                | Q(student__user__last_name__icontains=text)
                | Q(student__registration_number__icontains=text)
            )

        if data.get("student"):
            text = data["student"]
            records = records.filter(
                Q(student__user__first_name__icontains=text)
                | Q(student__user__last_name__icontains=text)
                | Q(student__registration_number__icontains=text)
            )

        if data.get("department"):
            records = records.filter(student__programme__department=data["department"])

        if data.get("academic_year"):
            records = records.filter(academic_year=data["academic_year"])

        if data.get("research_field"):
            records = records.filter(research_field=data["research_field"])

        if data.get("keyword"):
            records = records.filter(keywords__name__icontains=data["keyword"])

    records = records.distinct().order_by("-published_at")

    return render(
        request,
        "repository/search.html",
        {"form": form, "records": records, "count": records.count()},
    )


@login_required
def record_detail(request, pk):
    """One published record."""
    project = get_object_or_404(
        Project.objects.select_related(
            "student__user", "academic_year", "research_field",
            "student__programme__department", "supervisor",
        ).prefetch_related("keywords"),
        pk=pk,
        status=Project.Status.PUBLISHED,
    )

    if not can_read_project(request.user, project):
        if project.access_level == Project.AccessLevel.INTERNAL:
            return redirect(f"{reverse('login')}?next={request.path}")
        raise Http404("This record is not available.")

    return render(
        request,
        "repository/record_detail.html",
        {"project": project, "documents": project.documents.all()},
    )


@login_required
def document_download(request, pk):
    """Serve a document only to someone allowed to read its project."""
    from .models import ProjectDocument

    document = get_object_or_404(
        ProjectDocument.objects.select_related("project__student__user"), pk=pk
    )
    if not can_read_project(request.user, document.project):
        raise Http404("This document is not available.")

    # Counted with an update so two simultaneous downloads cannot overwrite
    # each other's increment.
    type(document).objects.filter(pk=document.pk).update(
        download_count=F("download_count") + 1
    )

    return FileResponse(
        document.file.open("rb"),
        as_attachment=True,
        filename=document.original_name or document.file.name.split("/")[-1],
    )
