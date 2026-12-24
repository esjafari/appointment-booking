# Phase 05 Review: Jalali helpers, working hours, days off and blocked times

Reviewer: Reviewer
Date: 2026-12-22
Final status: **PASS**

## Verification performed

All checks were run by the Reviewer against the live Docker Compose stack.
The Builder report was used only as a guide.

Commands run:

- `docker compose exec -T backend python manage.py check` -> exit 0, no issues.
- `docker compose exec -T backend python manage.py migrate` -> exit 0, no migrations to apply.
- `docker compose exec -T backend python manage.py makemigrations --check --dry-run` -> exit 0, no changes detected.
- Fresh-DB migration: created `appointment_db_fresh`, ran `migrate` with `POSTGRES_DB` override -> exit 0 (all migrations applied), then dropped the DB.
- `docker compose exec -T backend pytest tests/test_jalali.py tests/test_scheduling.py` -> 13 passed, 14 warnings (short SECRET_KEY).
- `docker compose exec -T backend pytest` -> 50 passed, 49 warnings.
- Admin registration: `WorkingHour`, `DayOff`, `BlockedTime` all present in `admin.site._registry`.
- Persian text scan of `apps/`: 0 hits outside `apps/common/messages.py`.
- `.env.example`: 0 `[TEMPLATE]`, 0 CRLF, 20 LF lines.
- Class-based views: no `@api_view` or function-based views in `apps/`.
- `jdatetime` import scan: imported only in `apps/common/jalali.py`.
- Extra manual API probes: bare-array PUT, touching ranges, invalid weekday, end==start, day-off create/get/delete/duplicate/invalid, blocked-time create/get/delete/invalid, object-level 403s, admin manage, public GETs, not-found 404s, cache invalidation for day-off and blocked-time. All passed.

## Acceptance criteria

| Criterion | Result | Evidence |
|-----------|--------|----------|
| `manage.py check` exits 0 | PASS | exit 0, no issues. |
| `migrate` exits 0 | PASS | no migrations to apply. |
| `makemigrations --check --dry-run` exits 0 | PASS | no changes detected. |
| Fresh DB migrations apply | PASS | `migrate` exit 0 on `appointment_db_fresh`. |
| `parse_jalali_date`/`format_jalali_date` round-trip (normal, Nowruz, leap 1403) | PASS | `test_roundtrip_normal`, `test_nowruz_boundary`, `test_leap_year_1403`. |
| Invalid Jalali dates raise `ValueError` | PASS | `test_invalid_dates`; manual probes for `1405-13-40`, `1404-12-30`. |
| Persian digits in Jalali input rejected | PASS | `test_invalid_dates` uses `۱۴۰۵-۱۰-۰۱`; manual probe returns 400. |
| Iranian weekday mapping correct; Tehran local day used | PASS | `test_iranian_weekday_and_tehran_day`. |
| `format_jalali_datetime` produces `YYYY-MM-DD HH:MM` | PASS | `test_format_jalali_datetime`. |
| `GET working-hours` returns stored ranges | PASS | `test_working_hours_put_get_replace`. |
| `PUT` replaces full week; overlapping/invalid ranges return 400 | PASS | `test_working_hours_put_get_replace`, `test_working_hours_overlap`, `test_working_hours_invalid_range`; manual probes. |
| Day-off create with Jalali date works; duplicate 400; delete 204; invalid 400 | PASS | `test_dayoff_create_get_duplicate_delete_invalid`; manual probes. |
| Blocked-time create/delete work; invalid range 400 | PASS | `test_blocked_time_create_delete_invalid`; manual probes. |
| Public GETs work; non-owner writes return 403 | PASS | `test_working_hours_object_level`; manual probes for customer/other-owner. |
| Slot cache keys `slots:{service_id}:*` cleared on commit | PASS | `test_cache_invalidation` (working-hours); manual probes (day-off, blocked-time). |
| All required tests pass | PASS | 13 passed in `test_jalali.py` + `test_scheduling.py`; 50 total. |
| No Persian text outside `apps/common/messages.py` (in `apps/`) | PASS | scan: 0 hits in `apps/`. |
| `.env.example` no `[TEMPLATE]`, LF line endings | PASS | 0 occurrences, 0 CRLF. |
| All views class-based | PASS | no `@api_view`; only class methods. |
| Admin registration (working hours, day-offs, blocked times) | PASS | all three in `admin.site._registry`. |
| Phase 04 carry-over fixes applied | PASS | `services/views.py`: `PermissionDenied(detail=PERMISSION_DENIED)` in `perform_create`; `ordering` guard in `_is_cacheable`. |

## Issues

### Medium severity

1. **`get_permissions` crashes when `self.request` is `None`.**
   - File: `apps/scheduling/views.py`, methods `get_permissions` in `WorkingHoursView`, `DayOffListCreateView`, `BlockedTimeListCreateView`.
   - What is wrong: each method does `if self.request.method == "GET"` without guarding for a `None` request. During schema generation (phase 09) DRF calls `get_permissions()` with `request=None`, which raises `AttributeError: 'NoneType' object has no attribute 'method'` and breaks `generateschema`.
   - Why it matters: phase 09 acceptance requires the schema to generate with no warnings; this latent bug will fail it.
   - Required change: guard with `if self.request is not None and self.request.method == "GET"` (default to the authenticated/owner-or-admin branch when request is `None`).

### Low severity

2. **Dead method `get_permissions_for` in `WorkingHoursView`.**
   - File: `apps/scheduling/views.py`.
   - What is wrong: `get_permissions_for(self, request)` is never called by DRF (which uses `get_permissions`); it duplicates permission logic.
   - Required change: remove it.

3. **Serializer validation messages are in English.**
   - File: `apps/scheduling/serializers.py` (`WorkingHourSerializer`, `BlockedTimeSerializer`).
   - What is wrong: messages such as `"weekday out of range"` and `"end_time must be after start_time"` are English. They do not reach users because the views override invalid results with Persian `INVALID_TIME_RANGE`, so this is cosmetic.
   - Required change: none blocking; optional to route through `apps/common/messages.py`.

4. **`WorkingHoursView.put` does not guard against `working_hours: null`.**
   - File: `apps/scheduling/views.py`.
   - What is wrong: `raw.get("working_hours", [])` returns `None` when the key is present with a null value, and `for item in None` raises `TypeError`.
   - Required change: use `raw.get("working_hours") or []`.

5. **Day-off duplicate race is not handled.**
   - File: `apps/scheduling/views.py`, `DayOffListCreateView.post`.
   - What is wrong: a concurrent duplicate passes the `exists()` check and then fails on the DB unique constraint with an unhandled `IntegrityError` (500). Concurrency is out of scope for this phase (phase 07).
   - Required change: none blocking for phase 05.

6. **Anonymous writes return 401, not 403.**
   - File: `apps/scheduling/views.py` (delete views use `IsAuthenticated`).
   - What is wrong: unauthenticated DELETE gets 401 instead of 403. Consistent with DRF auth defaults and phase 03/04 behavior.
   - Required change: none blocking.

7. **`tests/test_jalali.py` contains a Persian-digit literal.**
   - File: `tests/test_jalali.py`.
   - What is wrong: a Persian-digit string is used as test input to verify rejection. This is test data, not user-facing code; `apps/` is clean. A strict whole-repo Persian scan would still flag it.
   - Required change: none blocking (needed to test the requirement).

8. **`SECRET_KEY` default is short (27 bytes).**
   - File: `config/settings.py`.
   - What is wrong: produces `InsecureKeyLengthWarning` in tests. Pre-existing from phase 01.
   - Required change: none blocking.

## Weak tests

The 13 required tests exist, use the real database, and pass. Minor weaknesses:

1. `test_cache_invalidation` only verifies invalidation for working-hours PUT; day-off and blocked-time invalidation are not covered by the provided tests (verified manually by the Reviewer).
2. No test covers object-level permission denial on the delete endpoints (other owner / customer deleting another business's day-off or blocked time).
3. No test covers admin managing scheduling data.
4. No test covers the bare JSON array form of the working-hours PUT body.
5. No test covers touching (non-overlapping) ranges being accepted.
6. No test covers invalid weekday or `end == start` returning 400 (only `end < start` is covered).
7. No test covers blocked-time GET ordering or response shape beyond status.
8. No test covers day-off GET ordering.
9. No test covers `BUSINESS_NOT_FOUND` (404) for a non-existent business pk.
10. No test covers the `INVALID_JALALI_DATE` message body or `DAY_OFF_ALREADY_EXISTS` body (only status codes).

## Required changes

1. In `apps/scheduling/views.py`, guard `get_permissions` against `self.request is None` in `WorkingHoursView`, `DayOffListCreateView` and `BlockedTimeListCreateView`.
2. Remove the dead `get_permissions_for` method from `WorkingHoursView`.
3. Optional: guard `working_hours: null` in `WorkingHoursView.put`.