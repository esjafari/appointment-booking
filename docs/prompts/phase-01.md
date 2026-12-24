# Phase 01: Project Foundation and Docker Environment

You are the Builder for a Django/DRF clinic appointment booking system.
Read `REQUIREMENTS.md` first. This prompt is self-contained; follow it
exactly. Do not implement features from later phases.

## Goal
Create a runnable Django 5.2 project that starts in Docker Compose with
PostgreSQL 16, Redis 7, a Django backend, a Celery worker, Celery beat and
smtp4dev. Configure language (Persian), time zone (Asia/Tehran), Redis DB
separation, Celery and pytest. No business models or APIs in this phase
(except the default Django admin route).

## Files likely affected
- `requirements.txt`
- `Dockerfile`, `.dockerignore`
- `docker-compose.yml`
- `.env.example` (and local `.env` for testing, not committed)
- `.gitignore`
- `manage.py`
- `config/__init__.py`, `config/settings.py`, `config/urls.py`,
  `config/celery.py`, `config/wsgi.py`, `config/asgi.py`
- `apps/__init__.py`
- `pytest.ini`
- `tests/__init__.py`, `tests/test_settings.py`

## Requirements to implement
1. **Stack and dependencies** (see section 1.2): Python 3.12, Django 5.2 (LTS),
   Django REST Framework, djangorestframework-simplejwt,
   djangorestframework-simplejwt token blacklist app,
   drf-spectacular, django-filter, django-redis, redis, celery,
   django-celery-beat, jdatetime, python-dotenv, gunicorn, psycopg (or
   psycopg2-binary), pytest, pytest-django, fakeredis. Pin versions in
   `requirements.txt`.
2. **Django project layout** (section 14): `config/` at the project root,
   project package named `config`, `apps/` package for Django apps. Do not
   create app modules yet, only the `apps/__init__.py` package. Do not set
   `AUTH_USER_MODEL` in this phase (the custom user comes in phase 02).
3. **Settings from environment**: `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`,
   PostgreSQL settings (`POSTGRES_DB`, `POSTGRES_USER`,
   `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`) and email settings
   (`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`) are
   read from environment variables. `config/settings.py` loads `.env` from
   the project root with `python-dotenv` (if the file exists) for local runs.
   Compose passes the same variables to containers.
4. **Language, time zone, calendar** (section 5):
   - `LANGUAGE_CODE = "fa"`, `TIME_ZONE = "Asia/Tehran"`, `USE_TZ = True`,
     `CELERY_TIMEZONE = "Asia/Tehran"`.
   - `USE_I18N = True`.
5. **Database**: PostgreSQL via env vars. `DATABASES["default"]` uses
   `django.db.backends.postgresql`.
6. **Redis** (section 9): separate DBs.
   - Cache (`CACHES` with `django_redis.cache.RedisCache`): Redis DB 2.
   - Lock URL setting (for later use): Redis DB 3.
   - Celery broker and result backend: Redis DB 1
     (`CELERY_BROKER_URL`).
   - Add `.env.example` keys `REDIS_URL=redis://redis:6379/0`,
     `CELERY_BROKER_URL=redis://redis:6379/1`,
     `CELERY_RESULT_BACKEND=redis://redis:6379/1` exactly as in section 10.2,
     plus `REDIS_CACHE_URL=redis://redis:6379/2` and
     `REDIS_LOCK_URL=redis://redis:6379/3`. Settings read these values.
7. **Celery**: `config/celery.py` creates the Celery app named
   `config` (command `celery -A config worker -l info` and
   `celery -A config beat -l info` must work), reads settings with
   `config_from_object("django.conf:settings", namespace="CELERY")`, and
   autodiscovers tasks from installed apps. `config/__init__.py` imports the
   Celery app.
8. **URLs and DRF basics**: `config/urls.py` has `/admin/`, and includes
   API routes under `/api/v1/` (an empty include is fine). Set `REST_FRAMEWORK`
   defaults: JWT authentication (to be configured with simplejwt;
   `SIMPLE_JWT` lifetimes: access 10 minutes, refresh 1 day), default
   permission `AllowAny` (later phases override per view),
   `PageNumberPagination` with `PAGE_SIZE = 20`, and `DEFAULT_FILTER_BACKENDS`
   with `DjangoFilterBackend`, `SearchFilter`, `OrderingFilter`. Add
   `rest_framework`, `rest_framework_simplejwt.token_blacklist`,
   `django_filters`, `django_redis`, `django_celery_beat`, and
   `django_celery_results` (optional) to `INSTALLED_APPS` as needed.
9. **Docker Compose** (section 10.1): services `db` (postgres:16 with volume
   and healthcheck), `redis` (redis:7 with healthcheck), `backend` (Django on
   port 8000, development `runserver 0.0.0.0:8000`; map host port 8000),
   `worker` (`celery -A config worker -l info`), `beat`
   (`celery -A config beat -l info`), `smtp4dev` (web UI port 5000, SMTP
   port 25, persistent volume). `backend`, `worker`, `beat` depend on `db`
   and `redis` with `condition: service_healthy`. `worker` and `beat` also
   depend on `backend`. Backend mounts the project code for development.
   Do not set `version:` in the compose file. The backend container must
   expose the same env values as `.env`.
10. **Dockerfile**: based on `python:3.12-slim`, installs requirements,
    sets working directory `/app`, copies project, runs as root or a simple
    user (Gunicorn must be available in the image).
11. **pytest config** (section 12): `pytest.ini` sets
    `DJANGO_SETTINGS_MODULE = config.settings`, `python_files = tests.py test_*.py *_tests.py`,
    and `addopts = --reuse-db` (optional). Do not configure `fakeredis`
    patching yet.
12. **`.env.example`**: include all keys from items 3, 6 and 10.2 exactly.
    Update `.gitignore` to ignore `.env`, `__pycache__`, `*.pyc`, `.pytest_cache`,
    `db.sqlite3`, `.coverage` and media files. Add `.dockerignore`.
13. All code, names and comments are English. No Persian text in code in this
    phase.

## Acceptance criteria
- `docker compose up --build -d` starts all 6 services; `db` and `redis`
  are healthy; `backend`, `worker`, `beat`, `smtp4dev` are running.
- `docker compose exec backend python manage.py check` exits 0.
- `docker compose exec backend python manage.py migrate` exits 0 and applies
  Django built-in migrations to PostgreSQL.
- `config.settings` has `LANGUAGE_CODE == "fa"`, `TIME_ZONE == "Asia/Tehran"`,
  `USE_TZ is True`, `CELERY_TIMEZONE == "Asia/Tehran"`.
- Cache backend points to Redis DB 2 and the Celery broker URL points to
  Redis DB 1 (from env values).
- Celery worker connects to the broker without errors (container logs show
  the worker ready; no connection error).
- `docker compose exec backend pytest` runs and passes the smoke test.
- `.env` is not tracked by Git; `.env.example` exists with all required keys.
- smtp4dev web UI is reachable at `http://localhost:5000`.

## Required tests
File: `tests/test_settings.py` (pytest-django style, no DB needed where
possible).
1. **Time zone and language**
   - Input: import `django.conf.settings`.
   - Action: read settings values.
   - Expected result: `TIME_ZONE == "Asia/Tehran"`, `USE_TZ is True`,
     `LANGUAGE_CODE == "fa"`, `CELERY_TIMEZONE == "Asia/Tehran"`.
   - Expected status code: none (unit test).
2. **Redis DB separation**
   - Input: `settings.CACHES["default"]`, `settings.CELERY_BROKER_URL`.
   - Action: read the Redis URL strings.
   - Expected result: cache location ends with `/2`; broker URL ends with `/1`.
   - Expected status code: none.
3. **App configuration**
   - Input: `settings.INSTALLED_APPS`.
   - Action: check membership.
   - Expected result: includes `"rest_framework"`,
     `"rest_framework_simplejwt.token_blacklist"`, `"django_filters"`,
     `"django_celery_beat"`.
   - Expected status code: none.

## Constraints
- Stack: Python 3.12, Django 5.2, DRF, PostgreSQL 16, Redis 7, Celery 5,
  django-celery-beat, pytest + pytest-django.
- Follow `REQUIREMENTS.md` names and paths exactly.
- Use English for all code, names and comments.
- All DRF views in this project must be class-based (`APIView`,
  `GenericAPIView`/generics or `ViewSet`). Do not add function-based views.
- Do not commit `.env` or real secrets.
- Do not write to PostgreSQL with raw SQL; use Django management commands.

## Out of scope
- Custom `User` model and `AUTH_USER_MODEL` (phase 02).
- Business models, migrations beyond Django built-in, admin model registration.
- Any `/api/` endpoint other than the empty `/api/v1/` include and `/admin/`.
- Auth endpoints, JWT views, permissions.
- Celery tasks, beat schedules, emails.
- Swagger configuration.
- README content beyond a minimal placeholder (the full README is phase 10).

## Verification commands
Run these from the project root with a local `.env` copied from `.env.example`:
```bash
cp .env.example .env
docker compose up --build -d
docker compose ps
docker compose logs --tail=50 backend
docker compose exec backend python manage.py check
docker compose exec backend python manage.py migrate
docker compose exec backend pytest
docker compose exec worker celery -A config inspect ping
```
Also confirm `git status --short` does not list `.env` or
`db.sqlite3`, and open `http://localhost:5000` for smtp4dev.
