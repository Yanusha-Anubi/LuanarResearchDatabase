"""Create the role groups and put existing users in the right one."""

from django.db import migrations

ROLE_GROUPS = {
    "STUDENT": "Students",
    "LECTURER": "Lecturers",
    "LIBRARIAN": "Librarians",
    "DEPARTMENT_STAFF": "Department staff",
    "ADMINISTRATOR": "Administrators",
}


def create_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    User = apps.get_model("accounts", "User")

    groups = {
        role: Group.objects.get_or_create(name=name)[0]
        for role, name in ROLE_GROUPS.items()
    }
    for user in User.objects.all():
        group = groups.get(user.role)
        if group is not None:
            user.groups.add(group)


def remove_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name__in=ROLE_GROUPS.values()).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_groups, remove_groups),
    ]
