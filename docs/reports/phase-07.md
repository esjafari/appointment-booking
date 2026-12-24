# Phase 07 Report: Appointments, Redis lock, concurrency and status transitions

## Files changed

- `apps/appointments/locks.py` (new): Redis lock helper with `acquire_lock`, `release_lock`, `appointment_lock` context manager.
- `apps/appointments/services.py`: added sorting to `compute_slots`; added `book_appointment`, `pay_appointment`, `cancel_appointment`, `confirm_appointment`, `reject_appointment`, `complete_appointment`, `no_show_appointment`, `get_appointment_or_404`, and slot-cache invalidation helpers.
- `apps/appointments/serializers.py`: added `AppointmentSerializer`, `AppointmentCreateSerializer`; kept `SlotSerializer`.
- `apps/appointments/views.py`: added `AppointmentListCreateView`, `AppointmentDetailView`, and action views; kept `ServiceSlotsView`.
- `apps/appointments/urls.py`: added appointment routes.
- `apps/common/messages.py`: added phase 07 Persian messages.
- `tests/test_appointments.py` (new): 13 tests covering booking, concurrency, transitions, filters, permissions, cache invalidation, lock behavior.
- `apps/scheduling/views.py`: phase 06 cleanup already applied (None guard, dead method removal, null working_hours guard).

## Commands and results

- `docker compose exec -T backend python manage.py check` -> exit 0, no issues.
- `docker compose exec -T backend python manage.py migrate` -> exit 0, no migrations to apply.
- `docker compose exec -T backend python manage.py makemigrations --check --dry-run` -> exit 0, no changes detected.
- `docker compose exec -T backend pytest tests/test_appointments.py` -> 13 passed.
- `docker compose exec -T backend pytest` -> 74 passed.

## Tests and output

- `tests/test_appointments.py`: 13 passed.
- Full suite: 74 passed, 71 warnings (short SECRET_KEY, pre-existing).

## Deviations

- Lock release uses a GET/compare/DELETE sequence instead of a Lua script because fakeredis in this environment does not support Lua (`lupa` not installed). This preserves token-checked release behavior for tests.
- Slot cache invalidation is scheduled with `transaction.on_commit`; tests that verify invalidation use `transaction=True`.

## Open questions

- None.
