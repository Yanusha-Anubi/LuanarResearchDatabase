"""In-system notifications.

These are messages shown inside the application, not email and not mobile push.
Every decision that concerns a user writes one row here.
"""

from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class Notification(TimeStampedModel):
    class Kind(models.TextChoices):
        DECISION = "DECISION", "Supervision decision"
        CATALOGUE = "CATALOGUE", "Catalogue decision"
        SYSTEM = "SYSTEM", "System message"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.SYSTEM)
    title = models.CharField(max_length=200)
    message = models.TextField(blank=True)
    url = models.CharField(
        max_length=300,
        blank=True,
        help_text="Where the recipient should go to act on this.",
    )
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "notification"
        verbose_name_plural = "notifications"

    def __str__(self):
        return f"{self.recipient} - {self.title}"

    @property
    def is_read(self):
        return self.read_at is not None
