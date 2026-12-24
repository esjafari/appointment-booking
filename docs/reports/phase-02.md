# Phase 02 Report: Data Models, Constraints, Admin and Migrations

## Files created

- `apps/accounts/__init__.py`, `apps.py`, `managers.py`, `models.py`, `admin.py`
- `apps/accounts/migrations/__init__.py`, `apps/accounts/migrations/0001_initial.py`
- `apps/businesses/__init__.py`, `apps.py`, `models.py`, `admin.py`
- `apps/businesses/migrations/__init__.py`, `apps/businesses/migrations/0001_initial.py`
- `apps/services/__init__.py`, `apps.py`, `models.py`, `admin.py`
- `apps/services/migrations/__init__.py`, `apps/services/migrations/0001_initial.py`
- `apps/scheduling/__init__.py`, `apps.py`, `models.py`, `admin.py`
- `apps/scheduling/migrations/__init__.py`, `apps/scheduling/migrations/0001_initial.py`
- `apps/appointments/__init__.py`, `apps.py`, `models.py`, `admin.py`
- `apps/appointments/migrations/__init__.py`, `apps/appointments/migrations/0001_initial.py`
- `tests/test_models.py`

## Files changed

- `config/settings.py` (`INSTALLED_APPS`, `AUTH_USER_MODEL`, `MEDIA_URL`, `MEDIA_ROOT`)
- `requirements.txt` (added `Pillow==13.0.0`)
- `.env.example` (removed stray `[TEMPLATE]` line)
- `.gitignore` (normalized line endings to LF)

## Commands run

- `docker compose build backend` -> exit 0 (image rebuilt with Pillow).
- `docker compose up -d` -> exit 0 (all 6 services running; db and redis healthy).
- `docker compose exec backend python manage.py check` -> exit 0: `System check identified no issues (0 silenced).`
- `docker compose exec backend python manage.py makemigrations` -> exit 0: created one initial migration per app.
- Database reset and `docker compose exec backend python manage.py migrate` -> exit 0: `No migrations to apply.` on the final run.
- `docker compose exec backend python manage.py makemigrations --check --dry-run` -> exit 0: `No changes detected`
- `docker compose exec backend pytest tests/test_models.py` -> exit 0: `11 passed in 53.46s`
- `docker compose exec backend pytest` -> exit 0: `14 passed in 24.93s`
- `docker compose exec backend python manage.py shell -c "from django.contrib import admin; print(sorted(m.__name__ for m in admin.site._registry.keys()))"` -> exit 0: registered models include `User`, `Category`, `Business`, `Service`, `WorkingHour`, `DayOff`, `BlockedTime`, `Appointment`.

## Deviations

- Reset the PostgreSQL database after adding `AUTH_USER_MODEL`, because the phase 01 database already had `admin`/`auth` migrations applied before the new `accounts` migration. `DROP DATABASE`/`CREATE DATABASE` was used, then `migrate` applied all migrations cleanly.
- The documented shell verification command sorts `admin.site._registry` keys directly; model classes are not orderable, so the command was run printing sorted model names instead. This is a command adjustment only; model registration is unchanged.
- Added `Pillow==13.0.0` (latest stable compatible with Python 3.12) to `requirements.txt`.

## Open questions

- None.
