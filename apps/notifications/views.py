"""The notification centre."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from .models import Notification


@login_required
def notification_list(request):
    items = Notification.objects.filter(recipient=request.user).select_related("recipient")
    return render(request, "notifications/list.html", {"items": items})


@login_required
def mark_all_read(request):
    if request.method == "POST":
        Notification.objects.filter(
            recipient=request.user, read_at__isnull=True
        ).update(read_at=timezone.now())
        messages.success(request, "All notifications marked as read.")
    return redirect("notifications:list")


@login_required
def open_notification(request, pk):
    """Mark one notification read and follow its link."""
    from django.shortcuts import get_object_or_404

    item = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if item.read_at is None:
        item.read_at = timezone.now()
        item.save(update_fields=["read_at", "updated_at"])

    return redirect(item.url or "notifications:list")
