# LUANAR Research Database Management System (RDMS)

LUANAR's central repository for student research: submission, supervisor review,
library cataloguing and public discovery.

## Status

| Phase | Scope | State |
| --- | --- | --- |
| 1 | Foundation, PostgreSQL, environment configuration, ten apps, custom user model | Complete |
| 2 | Registration and login, profiles, role groups, academic structure | Complete |
| 3 | Research repository (project record, keywords, research field, supervisor, uploads) | Complete |
| 4 | Submission and review (submit, supervisor queue, decisions with comments, history) | Complete |
| 5 | Librarian operations (catalogue, access levels, publication, withdrawal) | Complete |
| 6 | Search and discovery (filters, record pages, access rules, similarity) | Complete |
| 7 | Dashboards and reporting (role dashboards, notifications, profiles, statistics, export) | Complete |
| 8 | Security and quality (access matrix, file checks, indexes, backup and restore) | Complete |

## Requirements

Python 3.14, PostgreSQL 18, and the packages in `requirements.txt`.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env          # then set DJANGO_SECRET_KEY and DB_* values
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Seed data is required before student registration works: at least one faculty,
one department, one programme and one academic year, with exactly one year
marked current.

Students choose an active lecturer with supervision enabled while saving their
project details. Before applying the required-supervisor migration to an
existing database, assign supervisors to any older projects that have none;
the migration stops with a clear error rather than guessing historical
assignments.

## Applications

`accounts` (identity, registration, role groups), `academics` (faculty,
department, programme, academic year, staff and student profiles), `repository`
(projects, research fields, keywords, versioned documents) and `core` (shared
base model, landing page), plus scaffolds for `submissions`, `cataloguing`,
`search`, `audit`, `notifications` and `reporting`.

## Roles and access

Five roles and five matching Django groups: Students, Lecturers, Librarians,
Department staff, Administrators. A signal keeps group membership in step with
the role field. Permissions are attached to groups by:

```powershell
python manage.py setup_role_permissions
```

## Backup and restore

Write a timestamped dump into `backups/`:

```powershell
.\venv\Scripts\python.exe manage.py backup_database
```

Restore into a scratch database first, and compare the row counts before trusting it:

```powershell
$env:PGPASSWORD = "your-password"
$dump = (Get-ChildItem backups\*.sql | Sort-Object LastWriteTime | Select-Object -Last 1).FullName
& "C:\Program Files\PostgreSQL\18\bin\createdb.exe" -U postgres -h localhost rdms_restore_check
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -h localhost -d rdms_restore_check -f $dump
& "C:\Program Files\PostgreSQL\18\bin\dropdb.exe" -U postgres -h localhost --force rdms_restore_check
```

This procedure was rehearsed on 10 November 2026: a 65 KB dump restored into a
fresh database with identical row counts for users, projects and migrations.

## Tests

```powershell
python manage.py test
```

## Layout

- `config/` project settings and URL configuration
- `apps/` the ten Django applications
- `templates/` server-rendered HTML
- `static/` CSS, JavaScript and images
- `media/` user uploads (development)
