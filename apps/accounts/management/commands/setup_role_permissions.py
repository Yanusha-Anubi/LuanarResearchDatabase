"""Attach model permissions to the five role groups.

Permissions are declared here, in one place, rather than in a migration, so the
mapping is easy to review and extend as new applications add models.
"""

from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError

REFERENCE_VIEWS = [
    "academics.view_faculty",
    "academics.view_department",
    "academics.view_programme",
    "academics.view_academicyear",
]

REPOSITORY_READ = [
    "repository.view_project",
    "repository.view_projectdocument",
    "repository.view_researchfield",
    "repository.view_keyword",
]

ROLE_PERMISSIONS = {
    "Students": REFERENCE_VIEWS
    + [
        "repository.add_project",
        "repository.change_project",
        "repository.add_projectdocument",
        "repository.change_projectdocument",
        "repository.view_project",
        "repository.view_projectdocument",
        "repository.view_researchfield",
        "repository.view_keyword",
    ],
    "Lecturers": REFERENCE_VIEWS
    + [
        "academics.view_studentprofile",
        "academics.view_staffprofile",
    ]
    + REPOSITORY_READ
    + [
        "repository.change_project",
        "repository.view_projectreview",
        "repository.add_projectreview",
    ],
    "Librarians": REFERENCE_VIEWS
    + [
        "academics.view_studentprofile",
        "academics.view_staffprofile",
    ]
    + REPOSITORY_READ
    + [
        "repository.change_project",
        "repository.change_projectdocument",
        "repository.view_projectreview",
        "repository.add_projectreview",
    ],
    "Department staff": REFERENCE_VIEWS
    + [
        "academics.view_studentprofile",
        "academics.view_staffprofile",
    ]
    + REPOSITORY_READ,
    "Administrators": [
        "accounts.view_user",
        "accounts.change_user",
        "accounts.add_user",
        "accounts.delete_user",
        "academics.view_faculty",
        "academics.add_faculty",
        "academics.change_faculty",
        "academics.delete_faculty",
        "academics.view_department",
        "academics.add_department",
        "academics.change_department",
        "academics.delete_department",
        "academics.view_programme",
        "academics.add_programme",
        "academics.change_programme",
        "academics.delete_programme",
        "academics.view_academicyear",
        "academics.add_academicyear",
        "academics.change_academicyear",
        "academics.delete_academicyear",
        "academics.view_staffprofile",
        "academics.add_staffprofile",
        "academics.change_staffprofile",
        "academics.delete_staffprofile",
        "academics.view_studentprofile",
        "academics.add_studentprofile",
        "academics.change_studentprofile",
        "academics.delete_studentprofile",
        "repository.view_researchfield",
        "repository.add_researchfield",
        "repository.change_researchfield",
        "repository.delete_researchfield",
        "repository.view_keyword",
        "repository.add_keyword",
        "repository.change_keyword",
        "repository.delete_keyword",
        "repository.view_project",
        "repository.add_project",
        "repository.change_project",
        "repository.delete_project",
        "repository.view_projectdocument",
        "repository.add_projectdocument",
        "repository.change_projectdocument",
        "repository.delete_projectdocument",
        "repository.view_projectreview",
        "repository.add_projectreview",
        "repository.change_projectreview",
        "repository.delete_projectreview",
    ],
}


class Command(BaseCommand):
    help = "Create the role groups and attach the declared permissions to each."

    def handle(self, *args, **options):
        for group_name, codenames in ROLE_PERMISSIONS.items():
            group, _ = Group.objects.get_or_create(name=group_name)

            permissions = []
            for dotted in codenames:
                app_label, codename = dotted.split(".", 1)
                try:
                    permissions.append(
                        Permission.objects.get(
                            content_type__app_label=app_label, codename=codename
                        )
                    )
                except Permission.DoesNotExist as exc:
                    raise CommandError(f"Unknown permission: {dotted}") from exc

            group.permissions.set(permissions)
            self.stdout.write(
                self.style.SUCCESS(f"{group_name}: {len(permissions)} permissions")
            )

        self.stdout.write(self.style.SUCCESS("Role permissions applied."))
