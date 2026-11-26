from django.contrib import admin

from .models import (
    AcademicYear,
    Department,
    Faculty,
    Programme,
    StaffProfile,
    StudentProfile,
)


@admin.register(Faculty)
class FacultyAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("code", "name")
    list_per_page = 25


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "faculty", "is_active")
    list_filter = ("is_active", "faculty")
    search_fields = ("code", "name", "faculty__name")
    list_select_related = ("faculty",)
    list_per_page = 25


@admin.register(Programme)
class ProgrammeAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "department", "level", "duration_years", "is_active")
    list_filter = ("level", "is_active", "department__faculty")
    search_fields = ("code", "name", "department__name")
    list_select_related = ("department",)
    list_per_page = 25


@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    list_display = ("label", "start_date", "end_date", "is_current")
    list_filter = ("is_current",)
    search_fields = ("label",)
    list_per_page = 25


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ("staff_number", "user", "staff_type", "department", "can_supervise")
    list_filter = ("staff_type", "can_supervise", "department")
    search_fields = (
        "staff_number",
        "user__username",
        "user__first_name",
        "user__last_name",
    )
    autocomplete_fields = ("user", "department")
    list_select_related = ("user", "department")
    list_per_page = 25


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = (
        "registration_number",
        "user",
        "programme",
        "admission_year",
        "year_of_study",
    )
    list_filter = ("programme__department__faculty", "admission_year")
    search_fields = (
        "registration_number",
        "user__username",
        "user__first_name",
        "user__last_name",
    )
    autocomplete_fields = ("user", "programme")
    list_select_related = ("user", "programme", "admission_year")
    list_per_page = 25
