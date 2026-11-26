from django.contrib import admin

from .models import Keyword, Project, ProjectDocument, ProjectReview, ResearchField


@admin.register(ResearchField)
class ResearchFieldAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("name",)
    list_per_page = 25


@admin.register(Keyword)
class KeywordAdmin(admin.ModelAdmin):
    list_display = ("name", "created_at")
    search_fields = ("name",)
    list_per_page = 25


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "student",
        "supervisor",
        "academic_year",
        "status",
        "access_level",
    )
    list_filter = ("status", "access_level", "research_field", "academic_year")
    search_fields = (
        "title",
        "student__registration_number",
        "student__user__first_name",
        "student__user__last_name",
        "supervisor__staff_number",
    )
    autocomplete_fields = ("student", "supervisor", "research_field", "academic_year")
    list_select_related = ("student", "supervisor", "academic_year", "research_field")
    filter_horizontal = ("keywords",)
    list_per_page = 25


@admin.register(ProjectDocument)
class ProjectDocumentAdmin(admin.ModelAdmin):
    list_display = ("project", "original_name", "version", "size_bytes", "created_at")
    list_filter = ("project__academic_year",)
    search_fields = ("project__title", "original_name")
    autocomplete_fields = ("project", "uploaded_by")
    list_select_related = ("project", "uploaded_by")
    readonly_fields = ("version", "checksum", "size_bytes", "original_name")
    list_per_page = 25


@admin.register(ProjectReview)
class ProjectReviewAdmin(admin.ModelAdmin):
    list_display = ("project", "decision", "reviewer", "created_at")
    list_filter = ("decision", "created_at")
    search_fields = ("project__title", "reviewer__staff_number", "comment")
    autocomplete_fields = ("project", "reviewer")
    readonly_fields = ("previous_status", "new_status", "created_at", "updated_at")
    list_select_related = ("project", "reviewer")
    list_per_page = 25

    def has_add_permission(self, request):
        # Reviews are recorded through the review page, never typed in by hand.
        return False
