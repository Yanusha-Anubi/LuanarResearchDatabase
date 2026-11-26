from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "recipient", "kind", "is_read", "created_at")
    list_filter = ("kind", "read_at")
    search_fields = ("title", "message", "recipient__username")
    autocomplete_fields = ("recipient",)
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25
