# Phase 06 Review: Availability slots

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
- `docker compose exec -T backend pytest tests/test_slots.py` -> 11 passed.
- `docker compose exec -T backend pytest` -> 61 passed, 49 warnings (short SECRET_KEY).
- Persian text scan of `apps/` (excluding `apps/common/messages.py`): 0 hits.
- `jdatetime` import scan: imported only in `apps/common/jalali.py`.
- Class-based views: no `@api_view` or top-level function-based views in `apps/`.
- Manual API probes: valid date, day-off, blocked time, active appointment, past date, invalid date, missing date, unknown/inactive service, response fields/offset, cache key, Tehran weekday. All passed.
- Cache invalidation probe: `slots:{service_id}:*` cleared on scheduling change (day-off create). Passed.
- Phase 05 carry-over cleanup verified in `apps/scheduling/views.py`: `get_permissions` guarded against `None` request in all three views; dead `get_permissions_for` removed; `working_hours: null` guarded.

## Acceptance criteria

| Criterion | Result | Evidence |
|-----------|--------|----------|
| `manage.py check` exits 0 | PASS | exit 0, no issues. |
| `migrate` exits 0 | PASS | no migrations to apply. |
| `makemigrations --check --dry-run` exits 0 | PASS | no changes detected. |
| Fresh DB migrations apply | PASS | `migrate` exit 0 on `appointment_db_fresh`. |
| Valid date returns slots with correct count, duration and times | PASS | `test_slots_generated_from_working_hours` (3 slots for 09:00-10:30, 30 min); manual probe returned 6 slots 09:00-12:00. |
| Day-off returns an empty list | PASS | `test_dayoff_returns_empty`; manual probe returned 0 slots. |
| Blocked time removes overlapping slots | PASS | `test_blocked_time_removes_slots`; manual probe removed only `09:30`. |
| Active appointment removes its slot | PASS | `test_active_appointment_removes_slot`; manual probe removed `09:00`. |
| Past times are removed | PASS | `test_past_slots_removed` (past date returns 200 empty); past slot_start <= now filtered in service. |
| Invalid Jalali date returns 400 | PASS | `test_invalid_jalali_date`; manual probes for `1405-13-40` and missing date -> 400. |
| Unknown or inactive service returns 404 | PASS | `test_unknown_service_returns_404`, `test_inactive_service_returns_404`; manual probes -> 404. |
| Output datetimes use `+03:30` and include Jalali fields | PASS | `test_response_fields_and_offset`; manual probe confirmed `+03:30` and `start_time_jalali`/`end_time_jalali`. |
| Cache key `slots:{service_id}:{gregorian_date}` is set after GET | PASS | `test_cache_key_set`; manual probe `cache.get('slots:1:2027-03-30')` is not None. |
| No Persian text outside `apps/common/messages.py` (in `apps/`) | PASS | scan: 0 hits in `apps/`. (tests/test_jalali.py has a Persian-digit literal, acceptable test data.) |
| All views are class-based | PASS | no `@api_view`; only class methods. |
| Phase 05 carry-over cleanup applied | PASS | all three items verified in `apps/scheduling/views.py`. |
| All required tests pass | PASS | 11 passed in `test_slots.py`; 61 total. |

## Issues

### Medium severity

None blocking. (No medium-severity defects found in the implemented scope.)

### Low severity

1. **Slots are not explicitly sorted when multiple working-hour ranges exist.**
   - File: `apps/appointments/services.py`, `compute_slots`.
   - What is wrong: `WorkingHour.objects.filter(...)` has no `order_by`. Slots are appended in DB/insertion order per range. If multiple ranges are stored out of order, the response slots may not be chronological.
   - Required change: add `.order_by("start_time")` to the working-hours query (and/or sort the final slot list by `start_time`).

2. **`test_past_slots_removed` does not directly exercise past-time filtering.**
   - File: `tests/test_slots.py`.
   - What is wrong: the test uses a past Jalali date with no working hours set, so the empty result could be due to missing working hours rather than the past-time filter. The "past times removed" criterion is only indirectly covered.
   - Required change: none blocking; strengthen by setting working hours on a date whose slots are all in the past and asserting an empty list.

3. **Serializer validation messages are in English.**
   - File: `apps/appointments/serializers.py` (`SlotSerializer`).
   - What is wrong: cosmetic; the view does not surface serializer validation errors for slots, so no user impact.
   - Required change: none blocking (consistent with phase 05 note).

4. **`SECRET_KEY` default is short (27 bytes).**
   - File: `config/settings.py`.
   - What is wrong: produces `InsecureKeyLengthWarning` in tests. Pre-existing from phase 01.
   - Required change: none blocking.

## Weak tests

The 11 required tests exist, use the real database, and pass. Minor weaknesses:

1. `test_past_slots_removed` does not set working hours (see issue 2).
2. `test_blocked_time_removes_slots` only asserts `09:30` is missing; it does not assert the full expected slot list or boundary (touching) behavior.
3. `test_active_appointment_removes_slot` only asserts `09:00` is missing; does not assert the remaining slots.
4. `test_slots_generated_from_working_hours` asserts count only, not individual slot times.
5. No test covers multiple working-hour ranges or their ordering.
6. No test covers a business with `inactive` status returning 404/empty (only service inactive is tested).
7. No test covers cache hit (second GET returns cached data without recomputation).
8. No test covers the `INVALID_JALALI_DATE`/`SERVICE_NOT_FOUND` response body (only status codes).
9. No test covers blocked-time or appointment boundary (touching) cases.

## Required changes

1. Optional but recommended: sort working hours / final slots by `start_time` in `apps/appointments/services.py` so multi-range responses are chronological.
2. Optional: strengthen `test_past_slots_removed` to set working hours on an all-past date.
3. No blocking changes required. Phase 06 acceptance criteria are met.