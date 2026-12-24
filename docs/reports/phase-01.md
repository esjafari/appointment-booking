# Phase 01 Report: Project Foundation and Docker Environment

## Files created/changed

Created:
- `requirements.txt` (pinned Python 3.12 compatible dependencies)
- `Dockerfile`
- `.dockerignore`
- `docker-compose.yml` (services: db, redis, backend, worker, beat, smtp4dev)
- `.env.example` (all keys from REQUIREMENTS.md sections 3, 6, 10.2)
- `manage.py`
- `config/__init__.py`
- `config/settings.py`
- `config/urls.py`
- `config/celery.py`
- `config/wsgi.py`
- `config/asgi.py`
- `apps/__init__.py`
- `pytest.ini`
- `tests/__init__.py`
- `tests/test_settings.py`
- `docs/reports/phase-01.md` (this report)
- `.env` (local copy of `.env.example`, ignored by Git, not committed)

Changed:
- `.gitignore` (added `.coverage` and `celerybeat-schedule`)

## TDD flow

1. Wrote `tests/test_settings.py`, `pytest.ini`, and the Docker files, without `config/`.
2. Ran pytest in the container. It failed because `config` did not exist yet:
   - `ImportError: No module named 'config'`
   - `pytest-django could not find a Django project (no manage.py file could be found).`
   - `pytest_exit=1`
3. Added minimal `config/` package, `apps/__init__.py`, and `manage.py`.
4. Rebuilt and ran all verification commands; all passed.

## Commands, exit codes and trimmed output

### Initial build attempt (transient Docker Hub error)

```text
$ docker compose build backend
failed to solve: python:3.12-slim: failed to resolve source metadata ... 403 Forbidden
build_exit=1
```

A retry of `docker pull python:3.12-slim` and the other images succeeded, and the build
worked in the next `docker compose up --build -d`.

### `cp .env.example .env`

Exit code: 0 (no output).

### `docker compose up --build -d`

Exit code: 0

```text
 Container appointment-booking-db-1 Healthy
 Container appointment-booking-redis-1 Healthy
 Container appointment-booking-backend-1 Started
 Container appointment-booking-worker-1 Started
 Container appointment-booking-beat-1 Started
 Container appointment-booking-smtp4dev-1 Started
```

### `docker compose ps`

Exit code: 0

```text
SERVICE    STATUS
backend    Up About a minute
beat       Up About a minute
db         Up About a minute (healthy)
redis      Up About a minute (healthy)
smtp4dev   Up About a minute
worker     Up About a minute
```

### `docker compose logs --tail=50 backend`

Exit code: 0

```text
Watching for file changes with StatReloader
Performing system checks...

System check identified no issues (0 silenced).
...
Django version 5.2.20, using settings 'config.settings'
Starting development server at http://0.0.0.0:8000/
```

### `docker compose exec backend python manage.py check`

Exit code: 0

```text
System check identified no issues (0 silenced).
```

### `docker compose exec backend python manage.py migrate`

Exit code: 0

```text
Operations to perform:
  Apply all migrations: admin, auth, contenttypes, django_celery_beat, django_celery_results, sessions, token_blacklist
Running migrations:
  Applying contenttypes.0001_initial... OK
  Applying auth.0001_initial... OK
  ...
  Applying token_blacklist.0013_alter_blacklistedtoken_options_and_more... OK
```

### `docker compose exec backend pytest`

Exit code: 0

```text
platform linux -- Python 3.12.16, pytest-9.2.0, pluggy-1.7.0
django: version: 5.2.20, settings: config.settings (from ini)
rootdir: /app
configfile: pytest.ini
plugins: django-4.14.0
collected 3 items

tests/test_settings.py ...                                               [100%]

============================== 3 passed in 0.43s ===============================
```

### `docker compose exec worker celery -A config inspect ping`

Exit code: 0

```text
->  celery@54a7fe68d571: OK
        pong

1 node online.
```

### Worker logs (connection check)

Exit code: 0

```text
------------------ celery@54a7fe68d571 v5.7.0 (collider)
.> app:         config:...
.> transport:   redis://:**@redis:6379/1
.> results:     redis://redis:6379/1
...
[INFO/MainProcess] Connected to redis://:**@redis:6379/1
[INFO/MainProcess] celery@54a7fe68d571 ready.
```

### Beat logs

Exit code: 0

```text
celery beat v5.7.0 (collider) is starting.
    . broker -> redis://:**@redis:6379/1
    . scheduler -> celery.beat.PersistentScheduler
[INFO/MainProcess] beat: Starting...
```

### smtp4dev web UI

```text
$ curl -s -o /dev/null -w "%{http_code}\n" http://localhost:5000
200
```

### Backend `/admin/`

```text
$ curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/admin/
302
```

### Git checks

```text
$ git status --short
?? .dockerignore
?? .env.example
?? .gitignore
?? Dockerfile
?? REQUIREMENTS.md
?? apps/
?? config/
?? docker-compose.yml
?? docs/
?? manage.py
?? pytest.ini
?? requirements.txt
?? tests/

$ git check-ignore -v .env celerybeat-schedule
.gitignore:1:.env	.env
.gitignore:11:celerybeat-schedule	celerybeat-schedule
```

`.env` and `db.sqlite3` are not listed by `git status`.

## Deviations from the prompt

- Added `django_celery_results` to `INSTALLED_APPS` (the prompt marks it optional).
- Added `celerybeat-schedule` to `.gitignore` because the beat container creates it in the
  bind-mounted project root at runtime.
- `docker compose run --rm --no-deps backend pytest` was used for the first failing test
  run because the stack was not started yet.
- The first `docker compose build backend` failed with a Docker Hub 403 error. Re-pulling
  the base images and re-running `docker compose up --build -d` succeeded.
- `README.md` was not created (only a minimal placeholder is allowed in this phase, and the
  prompt does not require it).

## Open questions

- None blocking. One note for phase 02: `apps/` exists as an empty package; app modules
  will be added there.
