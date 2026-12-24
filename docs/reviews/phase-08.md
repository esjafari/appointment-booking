# Phase 08 Review: Celery tasks, emails and auto-cancel schedule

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
- `docker compose exec -T backend pytest --create-db -q` (clean, single run) -> exit 0, `95 passed, 85 warnings in 339.78s`. The only warnings are the pre-existing short `SECRET_KEY` (`InsecureKeyLengthWarning`).
- `pytest --collect-only -q tests/test_tasks.py tests/test_appointments.py` -> 34 tests collected (19 in `tests/test_tasks.py`, 15 in `tests/test_appointments.py`).
- Task names and settings (via `manage.py shell`):
  - `send_booking_confirmation_email`, `send_status_change_email`, `send_appointment_reminder`: task names `apps.appointments.tasks.<name>`, `max_retries == 3`, `retry_backoff is True`, `autoretry_for == (Exception,)`.
  - `cancel_unpaid_appointment`: name `apps.appointments.tasks.cancel_unpaid_appointment`, `autoretry_for` absent (`None`), `retry_backoff` absent (`None`).
- Live worker: `celery -A config inspect registered` -> OK, all four tasks registered (`cancel_unpaid_appointment`, `send_appointment_reminder`, `send_booking_confirmation_email`, `send_status_change_email`).
- Live beat: `docker compose logs beat` shows `scheduler -> django_celery_beat.schedulers.DatabaseScheduler` at the 08:52 restart, and `Sending due task Cancel unpaid appointments (apps.appointments.tasks.cancel_unpaid_appointment)` every minute. Worker logs show the task received and succeeded with result `0` every minute up to the time of this review.
  - Note: the worker log has `Received unregistered task` errors at 08:47 for the three email tasks, before the 08:52 worker restart. After the restart the tasks are registered and were received and handled (they logged `Appointment ... not found` warnings and returned cleanly for old queued ids). This is a restart timing artifact, not a current failure.
- Beat/admin: `PeriodicTask` and `IntervalSchedule` are in `admin.site._registry` (django-celery-beat admin). Dev DB `PeriodicTask` rows: `celery.backend_cleanup` and `Cancel unpaid appointments` (`enabled=True`).
- Settings: `CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"`; default `EMAIL_BACKEND` is still SMTP with `EMAIL_HOST=smtp4dev`; `smtp4dev` container is running. `docker-compose.yml` keeps `celery -A config beat -l info` and the worker command.
- Persian text scan of `apps/` (`[\p{Arabic}]`): only `apps/common/messages.py` matches. All phase-08 constants exist there with the exact requested text: `PAYMENT_DEADLINE_CANCELLED_REASON`, `APPOINTMENT_STATUS_LABELS` (all six labels), `BOOKING_EMAIL_SUBJECT`/`BOOKING_EMAIL_BODY`, `STATUS_EMAIL_SUBJECT`/`STATUS_EMAIL_BODY`, `REMINDER_EMAIL_SUBJECT`/`REMINDER_EMAIL_BODY`.
- Persian text scan of `tests/`: only the pre-existing Persian-digit test input in `tests/test_jalali.py` (`"۱۴۰۵-۱۰-۰۱"`). No Persian text in `tests/test_tasks.py` or `tests/test_appointments.py`.
- `jdatetime` scan: imported only in `apps/common/jalali.py`.
- Class-based views scan of `apps/`: no `@api_view` and no function-based views.
- Out-of-scope scan: no `drf_spectacular`/Swagger, no `Notification` model, no SMS code. `config/urls.py` and `apps/appointments/urls.py` have no new endpoints. `docker-compose.yml` unchanged in behavior.
- Code inspection:
  - `apps/appointments/tasks.py`: four tasks with the required names and logic. Missing appointments log a warning and return. Email tasks send `fail_silently=False` from `DEFAULT_FROM_EMAIL`, log on failure and re-raise. Reminder uses `transaction.atomic()` + `select_for_update()`, re-checks status and `reminder_sent_at`, sets `reminder_sent_at` only after a successful send and saves only `reminder_sent_at` and `updated_at`. Auto-cancel filters expired `PENDING`, re-checks under lock, sets `CANCELLED` and the exact reason, invalidates the slot cache, schedules the status email with `transaction.on_commit`, logs and continues per appointment, returns the count, and has no `autoretry_for`.
  - `apps/appointments/services.py`: booking schedules the confirmation email and the 24-hour reminder (`apply_async(..., eta=start_time - 24h)`, skipped when that time has passed) through `transaction.on_commit`; pay, confirm, reject and cancel schedule the status email through `transaction.on_commit`; all scheduling goes through `_safe_call` which logs and swallows broker errors. `complete_appointment` and `no_show_appointment` enforce `start_time > now -> INVALID_APPOINTMENT_TRANSITION` both before and inside the lock.
  - `apps/appointments/locks.py`: one lazy client per URL, atomic Lua compare-and-delete with GET/compare/DELETE fallback, docstring matches behavior.
  - `apps/appointments/views.py`: `_action_wrapper`, unused `IsAdmin`/`to_tehran_date` imports and local `PD`/`NF` aliases are gone.
  - `apps/appointments/migrations/0002_beat_schedule.py`: `get_or_create` for the 1-minute interval and the enabled periodic task; reverse deletes the task and the unused interval.
- Tests inspected for real assertions (not only status codes): task output (recipient, subject, body content), retry attributes, failure logs and raises, booking API 201 when scheduling fails and when the email task fails, after-commit scheduling (`django_capture_on_commit_callbacks(execute=False)` then manual callbacks), `eta` equals `start_time - 24h`, no reminder within 24 hours, reminder idempotency and inactive statuses, failed send does not set `reminder_sent_at`, auto-cancel exact reason/cache invalidation/status subset/second run returns 0/single email scheduling, beat schedule interval and enabled flag, transition start-time rule (future 400 with message, past 200 for complete and no-show), strengthened phase-07 tests (payment deadline delta, concurrency result codes `[201, 409]` with captured worker errors, lock key absent after success and 409 with exact body, admin/other-owner listing, exact filter subsets, pagination shape, invalid-date 400 body, 404/403/400 message bodies, action permission denials, cache invalidation on pay/confirm/reject/cancel/complete/no-show).

## Acceptance criteria

| Criterion | Result | Evidence |
|-----------|--------|----------|
| `manage.py check` exits 0 | PASS | exit 0, no issues. |
| `migrate` exits 0 and `makemigrations --check --dry-run` shows no changes | PASS | `migrate` exit 0; `makemigrations` exit 0, `No changes detected`. |
| Fresh DB applies migrations including the beat data migration | PASS | `migrate` exit 0 on `appointment_db_fresh`; both appointments migrations and beat migrations applied; periodic task and interval rows present. |
| Booking schedules confirmation email and reminder with `eta`, after commit | PASS | `test_reminder_scheduling_on_booking`, `test_booking_tasks_scheduled_after_commit` pass; code uses `transaction.on_commit` and `apply_async(args=[id], eta=start_time - 24h)`; reminder skipped within 24 hours (`test_reminder_not_scheduled_within_24_hours`). |
| Pay, confirm, reject, cancel schedule status email after commit | PASS | `test_status_email_scheduled_on_actions` passes for all four actions; code uses `transaction.on_commit` in each service and `_schedule_status_email`. |
| Reminder sent at most once, records `reminder_sent_at`, skipped for inactive appointments | PASS | `test_reminder_task_sends_once`, `test_reminder_task_skips_inactive_statuses` (4 statuses), `test_reminder_task_failed_send_does_not_set_timestamp` pass; code re-checks under `select_for_update()` in `transaction.atomic()`. |
| Auto-cancel cancels only expired `PENDING`, uses exact reason, invalidates slot cache, is idempotent, returns count | PASS | `test_cancel_unpaid_appointment` passes (count 1 then 0, exact constant reason, cache key cleared, confirmed/future-pending/rejected/completed untouched, single email scheduling); code returns integer; live worker runs succeed with result `0`. |
| Periodic task in `django-celery-beat`, 1-minute interval, editable from Django admin | PASS | DB row `Cancel unpaid appointments`, enabled, `every=1`, `period=minutes`; `PeriodicTask`/`IntervalSchedule` in `admin.site._registry`; beat sends it every minute. |
| Three email tasks have `autoretry_for`, `max_retries=3`, `retry_backoff`; failures log and do not break booking/status changes | PASS | Shell verified attributes; `test_email_task_retry_settings`, `test_email_task_failure_logs_and_raises`, `test_booking_api_succeeds_when_email_scheduling_fails` pass; `_safe_call` logs scheduling errors. |
| All email subjects/bodies/status labels/auto-cancel reason are Persian constants in `messages.py`; no Persian code elsewhere | PASS | Persian scan shows only `apps/common/messages.py`; constants match the prompt text exactly. |
| Complete and no-show follow the start-time rule from section 4.6 | PASS | Code checks `start_time > timezone.now()` before and inside the lock; `test_transitions` asserts 400 `INVALID_APPOINTMENT_TRANSITION` on a future `CONFIRMED` appointment and 200 for past appointments for both actions. |
| `tests/test_tasks.py` passes with locmem backend and no live worker; full suite passes | PASS | 95 passed, exit 0; `tests/test_tasks.py` uses an autouse locmem `settings` fixture and calls tasks via `.apply()` / mocks `.delay` and `.apply_async`; 34 collected in the two phase test files. |
| Worker and beat start and connect; beat uses database scheduler and shows periodic task | PASS | `celery inspect registered` lists all four tasks; beat log shows `django_celery_beat.schedulers.DatabaseScheduler` and due-task lines every minute; worker log shows task received/succeeded. |
| No new endpoints; all views class-based; no out-of-scope work | PASS | URLs unchanged from phase 07; no `@api_view`/function views; no Swagger, `Notification`, SMS or admin stats. |
| Phase-07 carry-over cleanup applied | PASS | Start-time rule enforced; `_action_wrapper` and unused imports removed; lock docstring/atomic release and client reuse fixed; lock taken before slot query and slot re-validated inside transaction; weak tests strengthened. |
| Real test assertions and no code/prompt/plan edits by Builder beyond scope | PASS | Tests assert response bodies, cache keys, email content, call args and task attributes; repository files inspected. |

## Issues

### Medium severity

None.

### Low severity

1. **`release_lock` falls back on any `eval` exception, not only missing Lua.**
   - File: `apps/appointments/locks.py`, `release_lock`.
   - What is wrong: `try: client.eval(...) except Exception: pass` then GET/compare/DELETE. A real Redis error during `eval` (for example a connection error) silently switches to the non-atomic fallback.
   - Why it matters: Low; on real Redis the Lua script works, and lock release must never raise to the caller.
   - Required change: none blocking. Optional: catch only the missing-script/Lua-unavailable error, or log the exception before the fallback.

2. **Reminder email is sent inside the `select_for_update()` transaction.**
   - File: `apps/appointments/tasks.py`, `send_appointment_reminder`.
   - What is wrong: The SMTP call runs while the appointment row lock and transaction are open.
   - Why it matters: A slow SMTP server holds the row lock longer than needed. The prompt requires the check-and-set inside `transaction.atomic()` with `select_for_update()`, and a failed send must roll back, so this is a design trade-off.
   - Required change: none blocking.

3. **Beat data migration `get_or_create` does not repair an existing task.**
   - File: `apps/appointments/migrations/0002_beat_schedule.py`.
   - What is wrong: `PeriodicTask.objects.get_or_create(name=..., defaults={...})` fills the task, interval and enabled flag only when it creates the row. If a row with the same name exists with another task, interval or `enabled=False`, the migration leaves it unchanged.
   - Why it matters: Low; a fresh DB and the current dev DB both have the correct row.
   - Required change: none blocking. Optional: update the existing row when it exists, or leave as-is because `get_or_create` is what the prompt requested.

## Weak tests

The 19 tests in `tests/test_tasks.py` and 15 tests in `tests/test_appointments.py` exist, hit the real test database through DRF `APIClient`, and pass. All seven required test areas in the prompt are covered. Remaining weaknesses:

1. `test_cancel_unpaid_appointment` does not cover the requirement "if one appointment fails, log the error and continue with the others". The code has the per-appointment `try/except` and logging, but no test forces one item to fail while another is still cancelled.
2. `test_email_task_failure_logs_and_raises` checks the booking confirmation task only. The failure log + re-raise path of `send_status_change_email` is not tested (the reminder failure path is tested by `test_reminder_task_failed_send_does_not_set_timestamp`).
3. `test_status_change_email_task` checks the reason line for `CANCELLED` and `REJECTED` with a non-empty reason. It does not assert that the reason line is omitted when `cancel_reason` is empty.
4. The scheduling-failure path of `_safe_call` is tested on booking only (`test_booking_api_succeeds_when_email_scheduling_fails`). Pay, confirm, reject and cancel still return 200 when status email scheduling fails; there is no test for that.
5. The reverse operation of `0002_beat_schedule` is not tested.
6. `test_reminder_scheduling_on_booking` does not test the exact 24-hour boundary (`start_time - 24h == now` should not schedule). The within-24-hours case is tested with a dynamic slot.
7. Future complete/no-show 400 checks are assertions inside `test_transitions`, not a separate test function. The assertions exist for both actions.

## Required changes

None blocking.

Optional improvements:

1. Add tests for the weak areas above: per-appointment failure continue in auto-cancel, status-change task send failure, empty-reason status email, scheduling failure on status actions, and the reverse beat migration.
2. Optional: narrow the `eval` exception fallback in `release_lock` and log it.
3. No blocking changes: all phase-08 acceptance criteria are met, the fresh-DB migration passes, the worker and beat containers run the database scheduler and registered tasks, and the full suite passes (95 passed).
