from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Admin for the custom user model.

    Django's stock UserAdmin knows nothing about ``role``, so it is appended to
    the change and add forms here. Registering this class does not clash with
    django.contrib.auth.admin: that module registers the *default* User model,
    which is swapped out and therefore skipped by the admin index.
    """

    fieldsets = BaseUserAdmin.fieldsets + (
        ("LUANAR RDMS", {"fields": ("role",)}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("LUANAR RDMS", {"fields": ("role",)}),
    )
    list_display = (
        "username",
        "email",
        "first_name",
        "last_name",
        "role",
        "is_staff",
        "is_active",
    )
    list_filter = BaseUserAdmin.list_filter + ("role",)
    search_fields = ("username", "first_name", "last_name", "email")
