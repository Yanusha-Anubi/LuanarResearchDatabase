from django.db import migrations, models
import django.db.models.deletion


def require_existing_supervisors(apps, _schema_editor):
    Project = apps.get_model("repository", "Project")
    missing_count = Project.objects.filter(supervisor__isnull=True).count()
    if missing_count:
        raise RuntimeError(
            f"{missing_count} project(s) have no supervisor. Assign a supervisor "
            "to each existing project before applying this migration."
        )


class Migration(migrations.Migration):

    dependencies = [
        ("repository", "0007_alter_project_published_at_alter_project_status"),
    ]

    operations = [
        migrations.RunPython(
            require_existing_supervisors,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name="project",
            name="supervisor",
            field=models.ForeignKey(
                help_text="A member of staff may supervise several projects.",
                on_delete=django.db.models.deletion.PROTECT,
                related_name="supervised_projects",
                to="academics.staffprofile",
            ),
        ),
    ]
