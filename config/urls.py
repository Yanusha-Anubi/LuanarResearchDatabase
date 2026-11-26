"""URL configuration for the LUANAR RDMS project."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("apps.core.urls")),
    # Our own auth-related views first, then Django's built-in ones
    # (login, logout, password change, password reset).
    path("accounts/", include("apps.accounts.urls")),
    path("accounts/", include("django.contrib.auth.urls")),
    path("repository/", include("apps.repository.urls")),
    path("notifications/", include("apps.notifications.urls")),
    path("dashboard/", include("apps.reporting.urls")),
]
