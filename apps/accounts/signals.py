"""Keep a user's Django group consistent with their role.

Role answers "which part of the system is this person in?"; the group carries
the actual permissions. They are separate concepts, so the mapping between
them lives in exactly one place: ROLE_GROUP_MAP in models.py.
"""

from django.contrib.auth.models import Group
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import ROLE_GROUP_MAP, User


@receiver(post_save, sender=User)
def keep_role_group_in_sync(sender, instance, **kwargs):
    """Add the user to their role's group and drop any other role group."""
    group_name = ROLE_GROUP_MAP.get(instance.role)
    if group_name is None:
        return

    group, _ = Group.objects.get_or_create(name=group_name)
    instance.groups.add(group)

    stale = [name for name in ROLE_GROUP_MAP.values() if name != group_name]
    instance.groups.remove(*Group.objects.filter(name__in=stale))
