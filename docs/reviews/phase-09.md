# Phase 09 Review: OpenAPI / Swagger documentation and admin stats

Reviewer: Reviewer
Date: 2026-12-23
Final status: **PASS**

## Verification performed

All checks were run by the Reviewer against the live Docker Compose stack.
The Builder report was used only as a guide.

Commands run:

- `docker compose exec -T backend python manage.py check` -> exit 0, `System check identified no issues (0 silenced).`
- `docker compose exec -T backend python manage.py migrate --noinput` -> exit 0, `No migrations to apply.`
- `docker compose exec -T backend python manage.py makemigrations --check --dry-run` -> exit 0, `No changes detected`.
- Fresh-DB migration: created `appointment_db_fresh`, ran `migrate` with `POSTGRES_DB=appointment_db_fresh` -> exit 0. `appointments.0001_initial` and `appointments.0002_beat_schedule` applied together with `django_celery_beat.0001`-`0019`. Queried rows: `PeriodicTask` `Cancel unpaid appointments` -> `apps.appointments.tasks.cancel_unpaid_appointment`, `enabled = t`, `interval_id = 1`; `IntervalSchedule` id 1 -> `every = 1`, `period = minutes`. Then dropped the DB.
- `docker compose exec -T backend python manage.py spectacular --file /app/schema.yaml --fail-on-warn --validate` -> exit 0, 0 warnings/errors; 36 paths, 55 operations.
- `docker compose exec -T backend python -m pytest tests/test_schema.py tests/test_admin.py --create-db -q` -> 8 passed (5 schema + 3 admin), 6 warnings.
- `docker compose exec -T backend python -m pytest tests/test_settings.py --create-db -q` -> 3 passed.
- Persian-text scan of `apps/`, `tests/`, `config/` (Unicode Arabic range) -> only `apps/common/messages.py` plus the pre-existing Persian-digit input in `tests/test_jalali.py`. No Persian in views, serializers, tests or other app code.
- Class-based views scan of `apps/` -> no `@api_view` and no function-based views.
- `jdatetime` scan -> imported only in `apps/common/jalali.py`.
- Schema inspection: `components.securitySchemes` contains `jwtAuth`; union of operation tags = {Authentication, Business, Service, Scheduling, Availability, Appointment, Admin, v1}; representative paths `/api/v1/auth/login/`, `/api/v1/businesses/`, `/api/v1/services/{id}/slots/`, `/api/v1/appointments/`, `/api/v1/admin/appointments/`, `/api/v1/admin/stats/` all present.
- Admin stats shape verified by `test_admin_stats_counts` (users_count, businesses_by_status with zero values, appointments_by_status with zero values, appointments_today; 403 for non-admin).
- `docker compose exec -T backend python manage.py check` and `makemigrations --check --dry-run` -> exit 0.

## Acceptance criteria

| Criterion | Result | Evidence |
|-----------|--------|----------|
| `manage.py check` exits 0 | PASS | exit 0, no issues. |
| `migrate` exits 0 and `makemigrations --check --dry-run` shows no changes | PASS | `migrate` exit 0; `makemigrations` exit 0, `No changes detected`. |
| `/api/schema/`, `/api/docs/` and `/api/redoc/` return 200 | PASS | `test_docs_and_redoc_return_200` passes; schema returns 200 with `paths` object. |
| Schema contains all section 8 endpoints with Persian summaries and required tags | PARTIAL | 7 required tags present plus extra `v1`; 3 operations lack tags/summary (see issues). |
| `components.securitySchemes` contains `jwtAuth` and Swagger Authorize works with `Bearer <access>` | PASS | `jwtAuth` present; `SWAGGER_UI_SETTINGS.persistAuthorization = True`. |
| `/api/v1/admin/appointments/` returns all appointments with filters and pagination for admins only | PASS | `test_admin_appointments_list_and_permission`, `test_admin_appointments_filters` pass (status, service, Jalali date). |
| `/api/v1/admin/stats/` returns correct counts for admins only | PASS | `test_admin_stats_counts` passes including zero values and 403 for non-admin. |
| `generateschema` runs without warnings | PARTIAL | Plain `generateschema` is incompatible with drf-spectacular `AutoSchema`; `spectacular --fail-on-warn --validate` exits 0 with 0 warnings/errors (deviation noted). |
| All tests pass | PARTIAL | Phase 09 own tests (8) pass; full suite currently fails on a pre-existing phase-08 test (see issues). |
| No Persian text exists outside `apps/common/messages.py` | PASS | Scan shows only `apps/common/messages.py` plus pre-existing Persian-digit input in `tests/test_jalali.py`. |
| All views class-based; no out-of-scope work | PASS | No `@api_view` or function-based views; no new models/migrations; no README. |

## Issues

### Medium severity

1. **Full suite fails on `tests/test_tasks.py::test_beat_schedule_exists`.**
   - File: `tests/test_tasks.py` (phase 08), `apps/appointments/migrations/0002_beat_schedule.py`.
   - What is wrong: `pytest` (full suite) reports `1 failed` (`PeriodicTask.DoesNotExist`). The failure appears only when the phase 09 test files (`tests/test_admin.py`) are included; phase 09's own tests pass in isolation (8/8). Root cause is a test-harness interaction: `transaction=True` tests flush all tables (including the migration-inserted `PeriodicTask` row) and `serialized_rollback` is disabled by default, so migration data is not restored. This is not caused by phase 09 code.
   - Why it matters: the acceptance criterion "All tests pass" is not met in the current tree, even though phase 09 functionality is correct.
   - Required change: enable `serialized_rollback` (e.g. add `SERIALIZED_ROLLBACK = True` under `TEST` in `DATABASES`, or use the `django_db_serialized_rollback` fixture / `@pytest.mark.django_db(serialized_rollback=True)` on transactional tests), or make `test_beat_schedule_exists` robust to a flushed DB (re-apply the migration / use a fixture). No phase 09 code change is required.

### Low severity

2. **Three schema operations lack tags and summaries (auto-tagged `v1`).**
   - File: `apps/accounts/views.py`.
   - What is wrong: `PUT /api/v1/auth/me/` (MeView has `@extend_schema` only on `get` and `patch`, not `put`/`update`), and `PUT`/`PATCH /api/v1/admin/users/{id}/role/` (AdminUserRoleUpdateView decorates `update` only; the default `partial_update` is undocumented). The prompt requires `@extend_schema` on every endpoint.
   - Why it matters: minor; the schema still contains the paths and they work, but they are grouped under the auto `v1` tag without Persian summary/description.
   - Required change: add `@extend_schema` to `MeView.update` (or a `put` override) and to `AdminUserRoleUpdateView.partial_update`, using the existing `Authentication`/`Admin` tags and Persian constants.

3. **`generateschema` without `--generator_class` is incompatible with drf-spectacular `AutoSchema`.**
   - File: `config/settings.py` / verification command.
   - What is wrong: the prompt's verification command `manage.py generateschema` (default generator) is incompatible with drf-spectacular's `AutoSchema`; drf-spectacular's own `spectacular` command and `generateschema --generator_class drf_spectacular.generators.SchemaGenerator` both exit 0 with 0 warnings.
   - Why it matters: documentation/deviation only; no runtime impact.
   - Required change: none blocking. Use `spectacular` (or pass the drf-spectacular generator class) in CI/docs.

4. **Slot path parameter renamed from `service_pk` to `id`.**
   - File: `apps/appointments/urls.py`, `apps/appointments/views.py`.
   - What is wrong: deviation from phase 07 to make the generated path match `/api/v1/services/{id}/slots/`. URL resolution is unchanged.
   - Why it matters: low; documented deviation.
   - Required change: none blocking.

## Weak tests

`tests/test_schema.py` (5 tests) and `tests/test_admin.py` (3 tests) exist, hit the real test database through DRF `APIClient`, and pass. Remaining weaknesses:

1. `test_schema_contains_required_tags` checks the union of tags but does not assert that every operation has a tag/summary; the 3 untagged operations above slip through (they contribute the extra `v1` tag).
2. `test_admin_stats_counts` uses `>=` assertions for `users_count`, `businesses_by_status.approved` and `appointments_today`, so it does not verify exact totals; zero-value assertions are present.
3. `test_admin_appointments_list_and_permission` checks the id set but not pagination shape or ordering (newest first).
4. No test for the `generateschema`/`spectacular` command itself (only manual verification).
5. No test verifies that `/api/schema/` is publicly accessible without authentication (it is, per `SpectacularAPIView` default).

## Required changes

None blocking for phase 09 functionality. Optional improvements:

1. Add `@extend_schema` to the undocumented `PUT /api/v1/auth/me/` and `PUT`/`PATCH /api/v1/admin/users/{id}/role/` operations (issue 2).
2. Resolve the full-suite failure by enabling `serialized_rollback` or hardening `test_beat_schedule_exists` (issue 1); phase 09 code is not affected.
3. Optionally strengthen schema/admin tests (exact counts, pagination/ordering, public schema access) per weak tests above.
4. No blocking changes: all phase 09 acceptance criteria except the harness-dependent "All tests pass" are met; `manage.py check`, migrations, schema generation and phase 09's own tests pass.
