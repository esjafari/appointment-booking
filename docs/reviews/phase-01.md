# Phase 01 Review: Project Foundation and Docker Environment

Reviewer: Reviewer
Date: 2026-12-22
Final status: **PASS**

## Verification performed

All checks were run by the Reviewer against the live Docker Compose stack, not copied from the Builder's report.

### Acceptance criteria

| Criterion | Result | Evidence |
|-----------|--------|----------|
| `docker compose up --build -d` starts all 6 services; `db` and `redis` healthy | PASS | `docker compose ps` showed `backend`, `beat`, `smtp4dev`, `worker` Up; `db` Up (healthy); `redis` Up (healthy). |
| `docker compose exec backend python manage.py check` exits 0 | PASS | `System check identified no issues (0 silenced).`, exit 0. |
| `migrate` exits 0 and applies built-in migrations | PASS | `showmigrations` showed all `admin`, `auth`, `contenttypes`, `django_celery_beat`, `django_celery_results`, `sessions`, `token_blacklist` migrations applied; `migrate` exit 0 (`No migrations to apply.`). |
| `LANGUAGE_CODE == "fa"`, `TIME_ZONE == "Asia/Tehran"`, `USE_TZ is True`, `CELERY_TIMEZONE == "Asia/Tehran"` | PASS | Values read from `django.conf.settings` inside backend: `LANG fa TZ Asia/Tehran USE_TZ True CTZ Asia/Tehran`. |
| Cache points to Redis DB 2; broker points to Redis DB 1 (from env) | PASS | `CACHES["default"]["LOCATION"] = redis://redis:6379/2`, `CELERY_BROKER_URL = redis://redis:6379/1`, `CELERY_RESULT_BACKEND = redis://redis:6379/1`, `REDIS_URL = redis://redis:6379/0`, `REDIS_LOCK_URL = redis://redis:6379/3`. |
| Celery worker connects without errors | PASS | Worker log: `Connected to redis://:**@redis:6379/1`, `celery@... ready.` `celery -A config inspect ping` returned `pong`, `1 node online.` Only a non-fatal Celery `SecurityWarning` about running as root. Beat log shows `beat: Starting...` on the same broker. |
| `docker compose exec backend pytest` passes the smoke test | PASS | `3 passed in 0.60s`, exit 0. |
| `.env` not tracked; `.env.example` has required keys | PASS (with minor issue 1) | `git check-ignore -v .env` matched `.gitignore:1:.env`; `git status --short` does not list `.env` or `celerybeat-schedule`. `.env.example` contains all keys from REQUIREMENTS 3, 6, 10.2 plus `REDIS_CACHE_URL` and `REDIS_LOCK_URL`. |
| smtp4dev web UI reachable at `http://localhost:5000` | PASS | `curl` returned `200`. Signed volume `appointment-booking_smtp4dev_data` is mounted at `/smtp4dev` and contains `database.db`. |
| `/admin/` and `/api/v1/` routes exist | PASS | `/admin/` returns 302 (login redirect); `/api/v1/` returns 404 as expected for an empty include. |

### Code and scope checks
- `requirements.txt` pins all libraries named in the prompt and REQUIREMENTS 1.2 (Django 5.2.20, DRF, simplejwt, drf-spectacular, django-filter, django-redis, redis, celery, django-celery-beat, jdatetime, python-dotenv, gunicorn, psycopg[binary], pytest, pytest-django, fakeredis). Installed versions in the container match the pins.
- `config/settings.py`: loads `.env` with `python-dotenv`; reads `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, PostgreSQL and email settings from env; `DATABASES["default"]["ENGINE"]` is `django.db.backends.postgresql`; `USE_I18N = True`; required apps in `INSTALLED_APPS`; `REST_FRAMEWORK` defaults match the prompt; `SIMPLE_JWT` lifetimes are 10 minutes / 1 day. `AUTH_USER_MODEL` is not set. No Persian text in code (`[\u0600-\u06FF]` search over project code returned 0 matches).
- `config/celery.py` creates the `config` app, uses `config_from_object("django.conf:settings", namespace="CELERY")` and `autodiscover_tasks()`. `config/__init__.py` imports it.
- `config/urls.py`: `/admin/` and empty `/api/v1/` include.
- `Dockerfile`: `python:3.12-slim`, installs requirements, `WORKDIR /app`, copies project, Gunicorn installed and used as default CMD; Compose overrides backend with `runserver 0.0.0.0:8000`.
- `docker-compose.yml`: services `db`, `redis`, `backend`, `worker`, `beat`, `smtp4dev`; no `version:`; db/redis healthchecks; backend/worker/beat depend on db and redis with `condition: service_healthy`; worker/beat also depend on backend; backend mounts code and maps 8000; smtp4dev exposes 5000 and 25 with a persistent volume; all app services use `.env`.
- `pytest.ini` sets `DJANGO_SETTINGS_MODULE`, `python_files` and `--reuse-db`.
- Git has no commits yet, so `git diff` is not available. Scope was checked against the untracked file list (`git ls-files --others --exclude-standard`): only the files listed in the prompt plus `docs/` and `REQUIREMENTS.md`. No business models, app modules, API endpoints or `AUTH_USER_MODEL` exist; `apps/` contains only `__init__.py`.
- Edge cases from the general review prompt (role permissions, concurrent booking, expired appointment, cache invalidation) are out of scope for phase 01 and are not implemented, as the prompt requires. Nothing in the phase-01 code attempts them.

## Issues

1. **`.env.example`, line 1: stray `[TEMPLATE]` line.**
   The file starts with `[TEMPLATE]` before `DEBUG=True`. This is not an environment key and does not exist in REQUIREMENTS section 10.2. Both `python-dotenv` and Docker Compose silently ignore the line (verified: `cp .env.example .env` still parsed, and `docker compose config` exited 0), so it does not break the stack. It is still leftover text that does not belong in the template and can confuse readers or stricter env parsers. It must be removed.

2. **`.gitignore`: mixed line endings (cosmetic).**
   Lines 1-8 use CRLF and lines 9-10 use LF. Git ignores the entries correctly (`git check-ignore` verified `.env`, `.pytest_cache/`, `db.sqlite3`, `media/`, `celerybeat-schedule`). No behavioral impact.

## Missing or weak tests

The three tests required by the prompt exist in `tests/test_settings.py`, assert real settings values (no mocks, no weakened assertions), and pass. They are not sufficient to catch all Redis/DB requirements:

1. `test_redis_db_separation` checks only cache DB 2 and broker DB 1. It does not check that `settings.REDIS_LOCK_URL` ends with `/3` or that `CELERY_RESULT_BACKEND` ends with `/1`, although both are required in phase-01 item 6.
2. No test checks that settings actually come from environment variables (for example, that overriding `REDIS_CACHE_URL` or `CELERY_BROKER_URL` changes `settings`). A hard-coded value would pass the current tests.
3. No test checks that `.env.example` contains the required keys and has no malformed lines (issue 1 would have been caught).
4. No test checks `DATABASES["default"]["ENGINE"]`, `REST_FRAMEWORK` defaults, or `SIMPLE_JWT` lifetimes, although these are part of the phase-01 requirements.

## Required changes

None blocking. To close the review notes:
- Remove the `[TEMPLATE]` line from `.env.example`.
- Optional: normalize `.gitignore` line endings.
- Optional: strengthen `tests/test_settings.py` with the checks listed under missing or weak tests.
