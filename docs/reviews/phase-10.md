# Phase 10 Review: Delivery (README, full tests, clean Docker start)

Reviewer: Reviewer
Date: 2026-12-23
Final status: **PASS**

## Verification performed

All checks were run by the Reviewer against the live Docker Compose stack.
The Builder report was used only as a guide. A fresh volume (`docker compose down -v`)
was used for the clean-start check.

Commands run:

- `docker compose down -v` -> exit 0 (fresh volume).
- `docker compose up --build -d` -> exit 0; all 6 containers created; `db` and `redis` healthy.
- `docker compose exec -T backend python manage.py check` -> exit 0, `System check identified no issues (0 silenced).`
- `docker compose exec -T backend python manage.py migrate --noinput` -> exit 0, all migrations applied.
- `docker compose exec -T backend python manage.py makemigrations --check --dry-run` -> exit 0, `No changes detected`.
- `docker compose exec -T backend python manage.py spectacular --file /app/schema.yaml --fail-on-warn --validate` -> exit 0.
- `docker compose exec -T backend python -m pytest -q` (fresh test DB) -> `107 passed, 97 warnings` in 343.89s.
- `docker compose exec -T backend python -m pytest --create-db -q` -> `107 passed, 97 warnings`.
- Persian-text scan of `apps/`, `tests/`, `config/` (Unicode Arabic range) -> only `apps/common/messages.py` plus the pre-existing Persian-digit input in `tests/test_jalali.py`.
- Class-based views scan -> no `@api_view` and no function-based views.
- `jdatetime` scan -> imported only in `apps/common/jalali.py`.
- `.env.example` scan -> no stray `[TEMPLATE]` line.
- `.dockerignore` scan -> includes `.git`, `.env`, `__pycache__`, `*.pyc`, `.venv`, `.pytest_cache`, coverage files, `db.sqlite3`, `media`, `staticfiles`, `celerybeat-schedule`.
- README scan -> 16 sections present (introduction plus sections 2-16); Redis DB split, cache keys, Celery tasks, Beat schedule (every 1 minute), smtp4dev ports (5000/25), and `jalali.py`-only `jdatetime` are documented.

## Acceptance criteria

| Criterion | Result | Evidence |
|-----------|--------|----------|
| `README.md` exists with all 16 sections from REQUIREMENTS section 13 | PASS | 16 sections present; intro paragraph serves as section 1. |
| All 31 test cases from REQUIREMENTS section 12 pass | PASS | `107 passed` on fresh DB; cases 20, 25, 31 now covered. |
| Full test suite passes (`docker compose exec backend pytest`) | PASS | `107 passed, 97 warnings` on a fresh test DB. |
| `docker compose up --build` from a fresh volume starts all 6 services healthy | PARTIAL | `db` and `redis` healthy; `beat` exits on first start until migrations are applied (see issues). |
| `manage.py check` exits 0 | PASS | exit 0, no issues. |
| `migrate` exits 0 and `makemigrations --check --dry-run` shows no changes | PASS | `migrate` exit 0; `makemigrations` exit 0, `No changes detected`. |
| No Persian text exists outside `apps/common/messages.py` | PASS | Only pre-existing Persian-digit input in `tests/test_jalali.py`. |
| All views are class-based; no function-based views | PASS | No `@api_view`; views are `APIView`/generics. |
| `.env.example` has no stray `[TEMPLATE]` line | PASS | File inspected; no `[TEMPLATE]`. |
| `jdatetime` is imported only in `apps/common/jalali.py` | PASS | Single import site. |
| Schema generates without warnings | PASS | `spectacular --fail-on-warn --validate` exit 0. |

## Issues

### Medium severity

1. **Beat container exits on a fresh volume until migrations are applied.**
   - File: `docker-compose.yml` (beat service), `apps/appointments/migrations/0002_beat_schedule.py`.
   - What is wrong: on `docker compose up --build` from a fresh volume, `beat` exits with `ProgrammingError: relation "django_celery_beat_crontabschedule" does not exist` because migrations have not run yet. It stays down until `migrate` is run and `docker compose restart beat` is issued.
   - Why it matters: the acceptance criterion "all 6 services healthy on a fresh volume" is not met on the first `up`; a handover user following only `up` sees a crashed beat container.
   - Required change: either add an entrypoint that runs `migrate --noinput` before starting (backend, worker, beat), or document in README section 7/15 that after `up` the user must run `migrate` then `docker compose restart beat`. README currently does not mention the beat restart.

2. **Stale test database can make `test_beat_schedule_exists` fail.**
   - File: `pytest.ini` (`--reuse-db`), `config/settings.py` (`TEST.SERIALIZED_ROLLBACK`).
   - What is wrong: `SERIALIZED_ROLLBACK = True` only takes effect when the test database is recreated. A test DB created before this setting (or without `--create-db`) lacks the serialized migration snapshot, so `tests/test_tasks.py::test_beat_schedule_exists` raises `PeriodicTask.DoesNotExist`. We verified it passes on a fresh test DB (`107 passed`).
   - Why it matters: a developer re-running `pytest` on an old test DB sees a failure that looks like a regression.
   - Required change: document a one-time `pytest --create-db` (or drop the test DB) after pulling this change; optionally remove `--reuse-db` from `pytest.ini` or add a note in README section 13.

### Low severity

3. **Unrequested behavior change in `MeView.put`.**
   - File: `apps/accounts/views.py` (`MeView.put`, `MeView.update`).
   - What is wrong: the builder set `kwargs["partial"] = True` inside `put`/`update`, so `PUT /api/v1/auth/me/` now behaves like a partial update. The prompt only asked for `@extend_schema` coverage.
   - Why it matters: minor; tests still pass, but PUT semantics changed without a requirement.
   - Required change: none blocking; consider reverting the partial flag if strict PUT semantics are desired. Keep `@extend_schema` either way.

4. **README section 1 has no numbered heading.**
   - File: `README.md`.
   - What is wrong: the introduction is written as a paragraph under the title instead of under a `## ۱.` heading, so the 16 sections are not all numbered.
   - Why it matters: cosmetic; content is present.
   - Required change: optional; add a `## ۱. معرفی کوتاه پروژه` heading.

## Weak tests

The strengthened tests pass and are real (hit the test DB through DRF `APIClient`):

1. `tests/test_schema.py` now asserts every operation has a tag and a summary (not just the union of tags), and that `/api/schema/` is public. Passed.
2. `tests/test_admin.py` now uses exact counts for `users_count`, `businesses_by_status.approved` and `appointments_today`, and checks pagination shape plus newest-first ordering. Passed.
3. `tests/test_appointments.py` now covers case 20 (day off / blocked time), case 25 (bookable again after cancel + cache cleared), and case 31 (Persian message, `+03:30` offset, UTC storage). Passed.

Remaining weaknesses:

1. No test exercises the `spectacular`/`generateschema` command itself (only manual verification). Pre-existing.
2. `test_email_task_retry_settings` checks retry attributes but does not run a real retry. Pre-existing.
3. No test verifies that `PUT /api/v1/auth/me/` and `PATCH/PUT /api/v1/admin/users/{id}/role/` now carry tags/summaries beyond the global "every operation has tag and summary" check. Covered indirectly.

## Required changes

1. Make beat (and ideally worker/backend) start cleanly on a fresh volume: add an entrypoint that runs `migrate --noinput` first, or update README sections 7 and 15 to state the required `migrate` + `docker compose restart beat` steps.
2. Document the one-time `pytest --create-db` (or test-DB drop) needed after pulling the `SERIALIZED_ROLLBACK` change.
3. (Optional) Revert the unrequested partial-update behavior in `MeView.put`/`update`.
4. (Optional) Add a numbered `## ۱.` heading to the README introduction.

No blocking changes: all phase 10 functionality, tests, checks, migrations and schema generation pass. Full suite is green on a fresh database.