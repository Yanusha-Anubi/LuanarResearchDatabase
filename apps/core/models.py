"""Shared building blocks used across the LUANAR RDMS apps.

Abstract models only - this module never creates a database table.
"""

from django.db import models


class TimeStampedModel(models.Model):
    """Gives every model a consistent created/updated timestamp pair.

    Abstract, so each concrete model gets its own columns.
    """

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
