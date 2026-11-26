"""The single entry point for creating notifications."""

from .models import Notification


def notify(recipient, title, message="", url="", kind=Notification.Kind.SYSTEM):
    """Create one in-system notification for a user."""
    if recipient is None:
        return None
    return Notification.objects.create(
        recipient=recipient,
        title=title,
        message=message,
        url=url,
        kind=kind,
    )
