"""Write a timestamped pg_dump of the configured database.

A backup is only worth having if it can be restored, so the restore procedure is
documented in README.md and was rehearsed against a scratch database.
"""

import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

WINDOWS_FALLBACKS = [
    r"C:\Program Files\PostgreSQL\18\bin\pg_dump.exe",
    r"C:\Program Files\PostgreSQL\17\bin\pg_dump.exe",
    r"C:\Program Files\PostgreSQL\16\bin\pg_dump.exe",
]


def find_pg_dump():
    found = shutil.which("pg_dump")
    if found:
        return found
    for candidate in WINDOWS_FALLBACKS:
        if Path(candidate).exists():
            return candidate
    raise CommandError(
        "pg_dump was not found. Add PostgreSQL's bin directory to PATH, "
        "or set PG_DUMP to its full path."
    )


class Command(BaseCommand):
    help = "Write a timestamped SQL dump of the database to backups/."

    def add_arguments(self, parser):
        parser.add_argument(
            "--output-dir",
            default=None,
            help="Directory for the dump (default: <project>/backups).",
        )

    def handle(self, *args, **options):
        database = settings.DATABASES["default"]
        output_dir = Path(options["output_dir"] or settings.BASE_DIR / "backups")
        output_dir.mkdir(parents=True, exist_ok=True)

        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = output_dir / f"{str(database['NAME']).lower()}-{stamp}.sql"

        command = [
            os.environ.get("PG_DUMP") or find_pg_dump(),
            "--username", str(database["USER"]),
            "--host", str(database["HOST"] or "localhost"),
            "--port", str(database["PORT"] or "5432"),
            "--dbname", str(database["NAME"]),
            "--no-owner",
            "--no-privileges",
            "--file", str(target),
        ]

        environment = os.environ.copy()
        environment["PGPASSWORD"] = str(database["PASSWORD"])

        self.stdout.write(f"Dumping {database['NAME']} ...")
        try:
            result = subprocess.run(
                command, env=environment, capture_output=True, text=True
            )
        except OSError as error:
            raise CommandError(f"Could not run pg_dump: {error}") from error

        if result.returncode != 0:
            raise CommandError(f"pg_dump failed: {result.stderr.strip()}")

        size_kb = target.stat().st_size // 1024
        self.stdout.write(self.style.SUCCESS(f"Backup written to {target} ({size_kb} KB)"))
