# Phase 08 Report: Celery tasks, emails and auto-cancel schedule

## Files changed

- `apps/appointments/tasks.py` (new): four Celery tasks (`send_booking_confirmation_email`, `send_status_change_email`, `send_appointment_reminder`, `cancel_unpaid_appointment`) and email helpers. The three email tasks use `@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=3)`; the reminder uses `transaction.atomic()` + `select_for_update()` and `reminder_sent_at` for idempotency; the periodic task cancels only expired `PENDING` appointments, invalidates the slot cache, schedules the status email with `transaction.on_commit`, logs per-appointment errors and returns the cancelled count.
- `apps/appointments/services.py`: schedules the booking confirmation email and the 24-hour reminder (`apply_async(..., eta=start_time - 24h)`, skipped when that time has passed) after commit; schedules the status-change email after commit on pay, confirm, reject and cancel; wraps all scheduling calls in a safe helper that logs errors; enforces the start-time rule on `complete_appointment` and `no_show_appointment` before and inside the transaction lock (`INVALID_APPOINTMENT_TRANSITION`); acquires the booking lock before the slot query and re-validates the slot inside the transaction after `select_for_update()`.
- `apps/appointments/locks.py`: reuses one lazy Redis client per lock URL; atomic Lua compare-and-delete on real Redis with a GET/compare/DELETE fallback when Lua is unavailable; corrected the module docstring.
- `apps/appointments/views.py`: removed unused `_action_wrapper`, unused `IsAdmin`/`to_tehran_date` imports and the unused local `PD`/`NF` aliases.
- `apps/common/messages.py`: added `PAYMENT_DEADLINE_CANCELLED_REASON`, `APPOINTMENT_STATUS_LABELS`, `BOOKING_EMAIL_SUBJECT`/`BOOKING_EMAIL_BODY`, `STATUS_EMAIL_SUBJECT`/`STATUS_EMAIL_REASON_LINE`/`STATUS_EMAIL_BODY`, `REMINDER_EMAIL_SUBJECT`/`REMINDER_EMAIL_BODY`. All Persian text lives here.
- `config/settings.py`: added `CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"`.
- `apps/appointments/migrations/0002_beat_schedule.py` (new): data migration that creates the 1-minute `IntervalSchedule` and the enabled `PeriodicTask` `Cancel unpaid appointments` (`apps.appointments.tasks.cancel_unpaid_appointment`) with `get_or_create`; reverse deletes the task and the interval.
- `tests/test_tasks.py` (new): 19 tests for the tasks, scheduling on commit, retries, reminder idempotency, auto-cancel and the beat schedule.
- `tests/test_appointments.py`: updated `test_transitions` for the start-time rule (past `CONFIRMED` appointments created through the ORM for complete/no-show, plus 400 `INVALID_APPOINTMENT_TRANSITION` on future `CONFIRMED` appointments); added the future complete/no-show test; strengthened weak phase-07 tests (payment deadline delta, concurrency result codes `[201, 409]` and captured worker errors, duplicate-booking error body, lock key absent after success and conflict, admin and other-owner listing, exact filter subsets, pagination shape, invalid-date 400, action permission denials, error message bodies, cache invalidation on pay/confirm/reject/cancel/complete/no-show); removed the unused `threading` import; added an autouse fixture that stubs task dispatch so tests never require a live broker or worker.

## Commands and results

- `docker compose exec -T backend python manage.py check` -> exit 0, `System check identified no issues (0 silenced).`
- `docker compose exec -T backend python manage.py migrate` -> exit 0, `No migrations to apply.` (after `appointments.0002_beat_schedule` was applied successfully on the earlier run).
- `docker compose exec -T backend python manage.py makemigrations --check --dry-run` -> exit 0, `No changes detected`.
- `docker compose exec -T backend pytest tests/test_tasks.py` -> exit 0, `19 passed, 10 warnings in 54.32s`.
- `docker compose exec -T backend pytest tests/test_appointments.py` -> exit 0, `15 passed, 26 warnings in 99.92s`.
- `docker compose exec -T backend pytest --create-db -q` (clean single run) -> exit 0, `95 passed, 85 warnings in 319.61s`.
- `docker compose restart worker beat`; `docker compose logs --tail=50 worker beat`:
  - beat: `scheduler -> django_celery_beat.schedulers.DatabaseScheduler`, then `Scheduler: Sending due task Cancel unpaid appointments (apps.appointments.tasks.cancel_unpaid_appointment)`.
  - worker: registered `apps.appointments.tasks.cancel_unpaid_appointment`, `apps.appointments.tasks.send_appointment_reminder`, `apps.appointments.tasks.send_booking_confirmation_email`, `apps.appointments.tasks.send_status_change_email`; `Connected to redis://:**@redis:6379/1`; `celery@... ready.`; `Task apps.appointments.tasks.cancel_unpaid_appointment[...] received` and `succeeded ... : 0`.
- `docker compose exec -T backend python manage.py shell -c "from django_celery_beat.models import PeriodicTask; print(list(PeriodicTask.objects.values_list('name', 'task', 'enabled')))"` -> `[('celery.backend_cleanup', 'celery.backend_cleanup', True), ('Cancel unpaid appointments', 'apps.appointments.tasks.cancel_unpaid_appointment', True)]`.
- Persian text scan (`[\x{0600}-\x{06FF}\x{200C}]`) of `apps/`: only `apps/common/messages.py`. Scan of `tests/` for Persian letters: only the pre-existing Persian-digit test data in `tests/test_jalali.py`.
- `jdatetime` scan: imported only in `apps/common/jalali.py`.
- Class-based views scan: no `@api_view` and no function-based views in `apps/`.
- Status labels and auto-cancel reason checked against the prompt strings: all six labels and `مهلت پرداخت تمام شد` match exactly.
- Task attributes: the three email tasks expose `max_retries == 3`, `retry_backoff is True`, `autoretry_for == (Exception,)`; `cancel_unpaid_appointment` has no `autoretry_for`.

## Tests and output

- `tests/test_tasks.py`: 19 passed (confirmation email and missing appointment; status email content and reason; task retry settings; failed send logs and raises; booking API still returns 201 when scheduling fails and when the email task fails; pay/confirm/reject/cancel schedule the status email after commit; reminder sends once, sets `reminder_sent_at`, skips inactive statuses and missing appointments, failed send does not set the timestamp; reminder scheduling with `eta` for bookings more than 24 hours ahead and no reminder within 24 hours; scheduling only occurs when commit callbacks run; auto-cancel cancels only expired `PENDING`, sets the exact reason, invalidates the slot cache, schedules the status email, second run returns 0; beat schedule exists, is enabled and has a 1-minute interval).
- `tests/test_appointments.py`: 15 passed.
- Full suite: 95 passed, 85 warnings (short `SECRET_KEY`, pre-existing), exit 0.

## Deviations

- Installed `django-celery-beat` 2.9.0 names the `IntervalSchedule` duration field `every` (not `interval`). The data migration uses `every=1, period="minutes"` and the beat test asserts `interval.every == 1` and `interval.period == "minutes"`.
- `docker compose up -d worker beat` did not recreate the running containers after the code change, so `worker` and `beat` were restarted with `docker compose restart worker beat` to load the new settings and tasks. `docker-compose.yml` was not changed.
- Lock release uses an atomic Lua compare-and-delete when the client supports it and falls back to GET/compare/DELETE for fakeredis without lupa.
- Tests call tasks with `.apply(..., throw=True)` for failure cases and patch `.delay`/`.apply_async` for scheduling checks, so they need no live worker or broker.

## Open questions

- None.
