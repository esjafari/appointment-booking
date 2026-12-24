# Phase 05 Report: Jalali helpers, working hours, days off and blocked times

Builder: Builder
Date: 2026-12-22

## Files changed

- `apps/common/jalali.py` (new): Persian calendar helpers; only module importing `jdatetime`.
- `apps/common/messages.py`: added `INVALID_JALALI_DATE`, `INVALID_TIME_RANGE`, `WORKING_HOURS_OVERLAP`, `DAY_OFF_NOT_FOUND`, `BLOCKED_TIME_NOT_FOUND`, `DAY_OFF_ALREADY_EXISTS`.
- `apps/scheduling/serializers.py` (new): `WorkingHourSerializer`, `DayOffSerializer`, `BlockedTimeSerializer`.
- `apps/scheduling/views.py` (new): `WorkingHoursView`, `DayOffListCreateView`, `DayOffDeleteView`, `BlockedTimeListCreateView`, `BlockedTimeDeleteView`, plus ownership and slot-cache invalidation helpers.
- `apps/scheduling/urls.py` (new): scheduling routes.
- `apps/services/views.py`: cleanup from phase 04 review (PermissionDenied detail, ordering guard in `_is_cacheable`).
- `config/urls.py`: included scheduling routes.
- `tests/test_jalali.py` (new): 6 tests.
- `tests/test_scheduling.py` (new): 7 tests.

## Commands and results

- `docker compose exec backend python manage.py check` -> exit 0, "System check identified no issues (0 silenced)."
- `docker compose exec backend python manage.py migrate` -> exit 0, "No migrations to apply."
- `docker compose exec backend python manage.py makemigrations --check --dry-run` -> exit 0, "No changes detected".
- `docker compose exec backend pytest tests/test_jalali.py tests/test_scheduling.py` -> 13 passed.
- `docker compose exec backend pytest` -> 50 passed.

## Tests and output

- `tests/test_jalali.py`: 6 passed.
- `tests/test_scheduling.py`: 7 passed.
- Full suite: 50 passed, 49 warnings (short SECRET_KEY, pre-existing).

## Deviations

- None. Slot cache invalidation uses `cache.delete_pattern` inside `transaction.on_commit`.
- `jdatetime` imported only in `apps/common/jalali.py`.

## Open questions

- None. Phase 05 ready for review.