# Phase 10: Delivery: README, full tests and clean Docker start

You are the Builder for a Django/DRF clinic appointment booking system.
Read `REQUIREMENTS.md` first (especially sections 12, 13 and 15).
Phases 01-09 are done: the project runs in Docker Compose, and
authentication, businesses, categories, services, scheduling, Jalali helpers,
availability slots, appointments, Redis lock, status transitions, Celery tasks,
emails, auto-cancel, OpenAPI/Swagger documentation and admin stats are
implemented. This phase finishes delivery: README, full test coverage,
cleanup and a verified clean Docker start. Do not add new business logic,
models or migrations.

## Goal

Make the project ready to hand over. Write a complete `README.md` with all
16 sections from REQUIREMENTS section 13. Make sure every test case from
REQUIREMENTS section 12 passes. Fix the known full-suite failure from the
phase 09 review. Clean up `.dockerignore` and other delivery files. Verify
that `docker compose up --build` works from a fresh volume and all services
start healthy.

## Files likely affected

- `README.md` (new)
- `config/settings.py` (add `TEST` / `SERIALIZED_ROLLBACK` to `DATABASES`)
- `apps/accounts/views.py` (add `@extend_schema` to undocumented `PUT`/`PATCH` operations)
- `tests/test_schema.py` (optional strengthening per phase 09 review)
- `tests/test_admin.py` (optional strengthening per phase 09 review)
- `tests/test_appointments.py` (add missing section 12 cases if any)
- `.dockerignore` (cleanup)
- `.env.example` (remove stray `[TEMPLATE]` line)

## Requirements to implement

### 1. Fix full-suite test failure (phase 09 review issue 1)

The full test suite fails on `tests/test_tasks.py::test_beat_schedule_exists`
because `transaction=True` tests flush all tables (including the
migration-inserted `PeriodicTask` row) and `serialized_rollback` is disabled
by default.

Required change: add a `TEST` block to the `DATABASES["default"]` entry in
`config/settings.py` with `SERIALIZED_ROLLBACK = True`. This restores
migration data after transactional tests. No test code change is required.

### 2. Complete `@extend_schema` coverage (phase 09 review issue 2)

Add `@extend_schema` to the two undocumented operations in
`apps/accounts/views.py`:

- `MeView.update` (or a `put` override): tag `Authentication`, Persian
  summary/description, request/response serializers, relevant error codes.
- `AdminUserRoleUpdateView.partial_update`: tag `Admin`, Persian
  summary/description, request/response serializers, relevant error codes.

Use the existing Persian constants from `apps/common/messages.py`. No new
models or migrations.

### 3. README.md (all 16 sections from REQUIREMENTS section 13)

Write `README.md` in Persian (user-facing documentation). It must contain
all 16 sections listed in REQUIREMENTS section 13, in order:

1. Short project introduction and the problem it solves.
2. Main features and user roles.
3. Technologies used.
4. Prerequisites (Docker and Docker Compose).
5. Folder structure.
6. Environment variables and creating `.env` from `.env.example`.
7. Installation and running with Docker Compose and running without Docker.
8. Running migrations and creating superuser.
9. Swagger URL (`/api/docs/`), getting a token and using `Bearer`.
10. Explanation of where and why Redis is used (booking lock and cache) with
    key names and DB numbers.
11. Explanation of where and why Celery is used (tasks and Beat schedule) and
    how to see emails in smtp4dev.
12. List of important APIs with `curl` examples.
13. How to run tests.
14. Language, Jalali calendar and time zone: where Jalali is and where
    Gregorian, and the conversion rule in `jalali.py`.
15. Stopping services and common troubleshooting tips.
16. Limitations and future work.

Rules for README:
- All commands must match the real project structure and file paths.
- Use the real service names from `docker-compose.yml` (`db`, `redis`,
  `backend`, `worker`, `beat`, `smtp4dev`).
- Use the real environment variable names from `.env.example`.
- Use the real API paths from REQUIREMENTS section 8 (all under
  `/api/v1/`).
- Include the Redis DB split: DB 1 broker/results, DB 2 cache, DB 3 lock.
- Include the cache key names: `businesses:list`, `services:list:{business_id}`,
  `slots:{service_id}:{gregorian_date}`.
- Include the Celery task names and the Beat schedule (every 1 minute).
- Mention smtp4dev web UI at port 5000 and SMTP at port 25.
- Mention that `jdatetime` is imported only in `apps/common/jalali.py`.
- Do not include any code or tests in README; only documentation.

### 4. Test coverage of all cases in REQUIREMENTS section 12

Review the existing tests against the 31 cases in REQUIREMENTS section 12.
Add any missing tests. Known gaps to check:

- Case 20: booking on a day off and on a blocked time is rejected (currently
  only past and outside working hours are tested in `test_booking_non_bookable_or_past`).
- Case 25: after cancel, the cancelled time becomes bookable again and the
  slot cache for that day is cleared (currently cache clearing on booking is
  tested, but "bookable again after cancel" may not be).
- Case 31: API error messages are in Persian, `start_time` output has Tehran
  offset (`+03:30`), and time is stored as UTC in the database (partially
  tested; verify coverage).

Also fold in the optional test strengthening from the phase 09 review:

- `tests/test_schema.py`: assert that every operation has a tag and summary
  (not just the union of tags); assert `/api/schema/` is publicly accessible
  without authentication.
- `tests/test_admin.py`: use exact counts (not `>=`) for `users_count`,
  `businesses_by_status.approved` and `appointments_today`; verify pagination
  shape and newest-first ordering on the admin appointment list.

Do not weaken existing assertions. Do not add Persian text to tests.

### 5. `.dockerignore` and `.env.example` cleanup

- Remove the stray `[TEMPLATE]` line from `.env.example`.
- Review `.dockerignore` and ensure it excludes `.git`, `.env`, `__pycache__`,
  `*.pyc`, `.venv`, `.pytest_cache`, coverage files, `db.sqlite3`, `media`,
  `staticfiles`, and `celerybeat-schedule`. Add any missing entries.

### 6. Optional: phase 09 review low-severity cleanups

These are optional but recommended for final delivery. Fold them in if time
permits:

- `release_lock` fallback handling (phase 08 review carry-over).
- Reminder email scheduling inside transaction (phase 08 review carry-over).
- Beat migration `get_or_create` repair (phase 08 review carry-over).

Only apply if they do not introduce risk. Do not change core business logic.

### 7. Final verification

Run all verification commands. Confirm:
- `docker compose up --build` starts all 6 services healthy from a fresh
  volume.
- `manage.py check` exits 0.
- `migrate` exits 0 and `makemigrations --check --dry-run` shows no changes.
- Full test suite passes (`pytest`).
- No Persian text exists outside `apps/common/messages.py`.
- All views are class-based (no `@api_view` or function-based views).
- `jdatetime` is imported only in `apps/common/jalali.py`.

## Acceptance criteria

- `README.md` exists with all 16 sections from REQUIREMENTS section 13.
- All 31 test cases from REQUIREMENTS section 12 pass.
- Full test suite passes (`docker compose exec backend pytest`).
- `docker compose up --build` from a fresh volume starts all 6 services
  healthy.
- `manage.py check` exits 0.
- `migrate` exits 0 and `makemigrations --check --dry-run` shows no changes.
- No Persian text exists outside `apps/common/messages.py`.
- All views are class-based; no function-based views.
- `.env.example` has no stray `[TEMPLATE]` line.
- `jdatetime` is imported only in `apps/common/jalali.py`.

## Constraints

- Stack: Python 3.12, Django 5.2, DRF, drf-spectacular, PostgreSQL 16,
  Redis 7, Celery 5.
- All views must be class-based. No function-based views.
- All code, names, comments and tests are in English. All user-facing text
  (including README) is in Persian.
- `jdatetime` is imported only in `apps/common/jalali.py`.
- Use `timezone.now()` and timezone-aware datetimes everywhere.
- Do not edit `REQUIREMENTS.md`.
- Do not add models or migrations in this phase.
- Do not add new business logic or endpoints.
- Keep the existing test suite green; do not weaken assertions.

## Out of scope

- New features, endpoints or models.
- Real payment gateway, SMS, in-app notifications.
- Multi-timezone support.
- Frontend or mobile app.

## Verification commands

```bash
docker compose down -v
docker compose up --build -d
docker compose exec -T backend python manage.py check
docker compose exec -T backend python manage.py migrate --noinput
docker compose exec -T backend python manage.py makemigrations --check --dry-run
docker compose exec -T backend python -m pytest -q
docker compose exec -T backend python manage.py spectacular --file /app/schema.yaml --fail-on-warn --validate
```

Confirm no Persian text exists outside `apps/common/messages.py`. Confirm
`/api/docs/` shows the Authorize button and all required tags. Confirm all 6
services are healthy. Confirm README commands match the real project.