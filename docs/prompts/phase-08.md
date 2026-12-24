# Phase 08: Celery tasks, emails and auto-cancel schedule

You are the Builder for a Django/DRF clinic appointment booking system.
Read `REQUIREMENTS.md` first (especially sections 4.6, 4.8, 5.1, 9, 12.4 and
16). This prompt is self-contained; follow it exactly. Phases 01-07 are done:
the project runs in Docker Compose, and authentication, businesses,
categories, services, scheduling, Jalali helpers, availability slots and
appointments (booking with Redis lock, status transitions, filters) work.
Do not build Swagger, admin appointment endpoints, admin stats or README in
this phase.

## Goal

Run booking, status-change, reminder and auto-cancel emails in the background
with Celery. Schedule emails only after the database transaction commits.
Schedule the 24-hour reminder with `eta`, make it idempotent with
`reminder_sent_at`, and add a periodic task that cancels expired unpaid
`PENDING` appointments every minute with `django-celery-beat`. Also apply the
phase-07 carry-over fix for the start-time rule on `complete` and `no-show`.

## Files likely affected

- `apps/appointments/tasks.py` (new: Celery tasks and email helpers)
- `apps/appointments/services.py` (schedule tasks after commit; phase-07
  carry-over fix)
- `apps/common/messages.py` (Persian email subjects, bodies, status labels
  and auto-cancel reason)
- `config/settings.py` (`CELERY_BEAT_SCHEDULER` database scheduler)
- `apps/appointments/migrations/0002_beat_schedule.py` (new data migration
  for the periodic task)
- `tests/test_tasks.py` (new)
- `tests/test_appointments.py` (update the phase-07 transition tests; optional
  weak-test improvements from the phase-07 review)

## Requirements to implement

### 0. Cleanup carried over from phase 07 review (required)

1. Enforce the timing rule from REQUIREMENTS 4.6 in
   `complete_appointment` and `no_show_appointment`
   (`apps/appointments/services.py`):
   - `CONFIRMED -> COMPLETED` is allowed only after `start_time` has passed.
   - `CONFIRMED -> NO_SHOW` is allowed only after `start_time` has passed.
   - If `appointment.start_time > timezone.now()`, return 400
     `INVALID_APPOINTMENT_TRANSITION`.
   - Apply the check both before and inside the transaction lock.
   - Update `tests/test_appointments.py::test_transitions` so complete and
     no-show use a `CONFIRMED` appointment whose `start_time` is in the past
     (create it through the ORM). Add a test that complete and no-show on a
     future `CONFIRMED` appointment return 400.
2. Optional but recommended low-severity cleanup from the phase-07 review:
   - Remove the unused `_action_wrapper` and unused imports in
     `apps/appointments/views.py` (`IsAdmin`, `to_tehran_date`, local `PD`/`NF`
     imports) and the unused `threading` import in
     `tests/test_appointments.py`.
   - Fix the `apps/appointments/locks.py` docstring to match the real
     compare-and-delete behavior, or use an atomic compare-and-delete when the
     Redis client supports it.
   - Reuse one Redis client per URL in `locks.py` (lazily created) instead of
     creating a new client per call.
   - Acquire the booking lock before the slot query, or re-validate the slot
     inside the transaction after `select_for_update()`.
   - Strengthen weak tests from the phase-07 review where practical (payment
     deadline delta, concurrency result codes, lock key gone after success
     and conflict, admin and other-owner listing, exact filter subsets, cache
     invalidation on status actions, permission denials, error message
     bodies).

### 1. Persian message constants

Add these constants to `apps/common/messages.py` (all Persian user-facing
text lives only here):

- `PAYMENT_DEADLINE_CANCELLED_REASON = "مهلت پرداخت تمام شد"`
  (use this exact text; it is the auto-cancel reason from section 4.8).
- `APPOINTMENT_STATUS_LABELS`: a dict that maps each status code to a
  Persian label:
  - `PENDING`: `"در انتظار پرداخت"`
  - `CONFIRMED`: `"تاییدشده"`
  - `REJECTED`: `"ردشده"`
  - `CANCELLED`: `"لغوشده"`
  - `COMPLETED`: `"انجام‌شده"`
  - `NO_SHOW`: `"عدم حضور"`
- `BOOKING_EMAIL_SUBJECT = "تایید رزرو نوبت"`
- `BOOKING_EMAIL_BODY`: Persian body template with placeholders for the user
  full name, business name, service name, Jalali start time
  (`start_time_jalali`), price, and appointment id. Example content: greeting,
  "نوبت شما با موفقیت ثبت شد.", the service, business, date and time,
  price, and the payment deadline reminder.
- `STATUS_EMAIL_SUBJECT = "تغییر وضعیت نوبت"`
- `STATUS_EMAIL_BODY`: Persian body template with placeholders for the user
  full name, business name, service name, Jalali start time, Persian status
  label, and an optional reason line. Include the reason only when it is not
  empty.
- `REMINDER_EMAIL_SUBJECT = "یادآوری نوبت"`
- `REMINDER_EMAIL_BODY`: Persian body template with placeholders for the
  user full name, business name, service name, and Jalali start time.
- Reuse `PAYMENT_DEADLINE_EXPIRED` if useful.

Templates are plain strings formatted in Python; no Persian text in `tasks.py`,
`services.py` or tests.

### 2. Celery tasks (`apps/appointments/tasks.py`)

Create four tasks. Task names must be stable because Beat and hidden tests
use them:

1. `apps.appointments.tasks.send_booking_confirmation_email(appointment_id)`
   - Load the appointment with `user`, `business`, `service`.
   - If the appointment does not exist, log a warning and return (no retry).
   - Send one email to `appointment.user.email` with `BOOKING_EMAIL_SUBJECT`
     and `BOOKING_EMAIL_BODY` formatted with the appointment data. Use
     `DEFAULT_FROM_EMAIL` as sender and `fail_silently=False`.
   - Include the Jalali start time via the existing Jalali helpers
     (`start_time_jalali` format `YYYY-MM-DD HH:MM`, Tehran time).

2. `apps.appointments.tasks.send_status_change_email(appointment_id)`
   - Load the appointment with `user`, `business`, `service`.
   - If missing, log a warning and return.
   - Send one email to `appointment.user.email` using
     `STATUS_EMAIL_SUBJECT` and `STATUS_EMAIL_BODY`, with the current status
     mapped through `APPOINTMENT_STATUS_LABELS` and `cancel_reason` when it is
     not empty (use it for `CANCELLED` and `REJECTED`).

3. `apps.appointments.tasks.send_appointment_reminder(appointment_id)`
   - Idempotent reminder. Return without sending when:
     - the appointment does not exist;
     - the status is not `PENDING` or `CONFIRMED` (inactive appointments
       never get a reminder);
     - `reminder_sent_at` is already set.
   - Otherwise send one email to `appointment.user.email` using
     `REMINDER_EMAIL_SUBJECT` and `REMINDER_EMAIL_BODY`.
   - After a successful send, set `reminder_sent_at = timezone.now()` on the
     appointment. Do not set it if sending fails.
   - Make the check-and-set safe against duplicates: use
     `transaction.atomic()` and `select_for_update()` on the appointment,
     re-check the conditions inside the lock, and save only
     `reminder_sent_at` and `updated_at`.

4. `apps.appointments.tasks.cancel_unpaid_appointment()`
   - Periodic task. Find `PENDING` appointments whose `payment_deadline` is
     before `timezone.now()`.
   - For each one, inside `transaction.atomic()` with `select_for_update()`,
     re-check that the status is still `PENDING` and the deadline has passed.
     Then set status to `CANCELLED`, set
     `cancel_reason = PAYMENT_DEADLINE_CANCELLED_REASON`, save, invalidate the
     slot cache for the appointment's service and Tehran date (reuse the
     existing invalidation helper), and schedule
     `send_status_change_email.delay(appointment.id)` with
     `transaction.on_commit`.
   - Do not touch `CONFIRMED` or any other status, even when its
     `payment_deadline` has passed.
   - The task is idempotent: a second run cancels nothing, changes no reason
     and sends no duplicate emails.
   - If one appointment fails, log the error and continue with the others.
   - Return the number of cancelled appointments (an integer).
   - Do not use `autoretry_for` on this periodic task; it runs again in one
     minute.

Email task retry settings (required by section 4.8):
- The three email tasks use `@shared_task(autoretry_for=(Exception,),
  retry_backoff=True, max_retries=3)` (or equivalent Celery decorator
  options).
- On a send failure, log the error with the logger and re-raise it so Celery
  registers the retry. Never swallow the exception silently in the task.
- Task failure must not break booking or a status change: tasks run only
  after commit through `.delay` / `.apply_async`.

### 3. Scheduling tasks after commit (`apps/appointments/services.py`)

All task scheduling must use `transaction.on_commit`. Define small helper
functions so the rules are in one place (for example in `services.py` or
`tasks.py`). Avoid circular imports between `services.py` and `tasks.py`
(import inside functions if needed).

1. **On booking** (`book_appointment`, after a successful commit):
   - Schedule `send_booking_confirmation_email.delay(appointment.id)`.
   - Compute `reminder_time = appointment.start_time -
     datetime.timedelta(hours=24)`. If `reminder_time > timezone.now()`,
     schedule `send_appointment_reminder.apply_async(args=[appointment.id],
     eta=reminder_time)`. If 24 hours before `start_time` has already passed,
     do not schedule a reminder.
2. **On pay, confirm, reject and cancel** (all actors, including owner and
   admin): schedule `send_status_change_email.delay(appointment.id)` after
   commit, with the new status and cancel reason already saved.
3. **On auto-cancel** (in the `cancel_unpaid_appointment` task): schedule
   `send_status_change_email.delay(appointment.id)` after commit, as described
   in task 4 above.
4. Wrap `.delay` / `.apply_async` calls in `try/except Exception`, log the
   error, and do not let a broker or scheduling error break the booking or
   status change.

### 4. Beat schedule (`django-celery-beat`)

- In `config/settings.py`, set
  `CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"`
  so the beat container reads the schedule from the database.
- Add a data migration `apps/appointments/migrations/0002_beat_schedule.py`
  that creates:
  - an `IntervalSchedule` with `interval=1`, `period="minutes"`;
  - a `PeriodicTask` with `name="Cancel unpaid appointments"`,
    `task="apps.appointments.tasks.cancel_unpaid_appointment"`, the 1-minute
    interval, and `enabled=True`.
  Use `get_or_create` so the migration is safe. The reverse operation deletes
  the periodic task and the interval.
- The periodic task must be visible and editable in the Django admin through
  the existing `django_celery_beat` registration (no custom admin needed).
- Do not change `docker-compose.yml` unless the existing `worker` and `beat`
  services cannot run with the database scheduler. The beat command stays
  `celery -A config beat -l info`.

### 5. Tests (`tests/test_tasks.py`)

Use pytest-django. Share fixture patterns with `tests/test_appointments.py`.
Use the `locmem` email backend with `override_settings` or a fixture
(`EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"`); do not
change the default SMTP settings in `config/settings.py`. Tests must not
require a running Celery worker or a real Redis broker: call tasks directly,
use `CELERY_TASK_ALWAYS_EAGER` / `.apply()` where needed, and patch
`.delay` / `.apply_async` to capture scheduling. For `on_commit` callbacks in
tests, use `django_capture_on_commit_callbacks(execute=True)` or
`@pytest.mark.django_db(transaction=True)`.

Cover at least:

1. Booking confirmation task sends one email to the customer email with
   Persian content (service and business name present). A missing appointment
   logs no error and sends nothing.
2. Email task retry: patch `send_mail` to raise; the task logs the error and
   raises. The task has `max_retries == 3`, `retry_backoff` enabled and
   `autoretry_for` covering exceptions. A booking API call still returns 201
   when the email task fails or scheduling fails.
3. Status change email task sends one email with the new Persian status label
   and the reason for cancel/reject. Pay, confirm, reject and cancel each
   schedule the status email after commit.
4. Reminder task sends one email, sets `reminder_sent_at`, and a second run
   sends no email. It sends nothing for `CANCELLED`, `REJECTED`, `COMPLETED`
   and `NO_SHOW` appointments. A failed send does not set `reminder_sent_at`.
5. Reminder scheduling on booking: booking more than 24 hours before
   `start_time` schedules the confirmation email and the reminder with `eta`
   equal to `start_time - 24h`; booking less than 24 hours before `start_time`
   schedules the confirmation email only. Both are scheduled after commit.
6. `cancel_unpaid_appointment`: cancels expired `PENDING` appointments with
   status `CANCELLED` and `cancel_reason == PAYMENT_DEADLINE_CANCELLED_REASON`;
   does not touch `CONFIRMED` appointments with an expired deadline, future
   `PENDING` appointments, or other statuses; invalidates the slot cache;
   schedules the status email; a second run cancels 0 appointments.
7. Beat schedule: the `PeriodicTask` for
   `apps.appointments.tasks.cancel_unpaid_appointment` exists, is enabled, and
   has a 1-minute interval.

Keep the existing phase-07 tests passing after the carry-over cleanup.

## Acceptance criteria

- `manage.py check` exits 0.
- `migrate` exits 0, and `makemigrations --check --dry-run` shows no changes.
- Booking schedules the confirmation email and, when `start_time - 24h` is
  in the future, the reminder with `eta`; all scheduling uses
  `transaction.on_commit`.
- Pay, confirm, reject, cancel and auto-cancel schedule the status-change
  email after commit.
- The reminder is sent at most once, records `reminder_sent_at`, and is
  skipped for inactive appointments.
- `cancel_unpaid_appointment` cancels only expired `PENDING` appointments
  with reason `مهلت پرداخت تمام شد`, invalidates the slot cache, is
  idempotent, and returns the number of cancelled appointments.
- The periodic task is in `django-celery-beat` with a 1-minute interval and
  is editable from the Django admin.
- The three email tasks have `autoretry_for`, `max_retries=3` and
  `retry_backoff`; email failures are logged and do not break booking or
  status changes.
- All email subjects, bodies, status labels and the auto-cancel reason are
  Persian constants in `apps/common/messages.py`; no Persian text exists in
  other project code.
- Complete and no-show follow the start-time rule from section 4.6.
- `tests/test_tasks.py` passes with the `locmem` backend and without a live
  worker, and the full test suite passes.
- The worker and beat containers start and connect; beat uses the database
  scheduler and shows the periodic task.

## Constraints

- Stack: Python 3.12, Django 5.2, DRF, PostgreSQL 16, Redis 7, Celery 5,
  django-celery-beat, pytest.
- All views must be class-based. No function-based views. Do not add new
  endpoints in this phase.
- All code, names, comments and tests are in English. All user-facing text
  (including email text) is in Persian and lives only in
  `apps/common/messages.py`.
- `jdatetime` is imported only in `apps/common/jalali.py`.
- Use `timezone.now()` and timezone-aware datetimes everywhere.
- Do not edit `REQUIREMENTS.md`.
- Do not add a `Notification` model, SMS, or in-app notifications.
- Do not change the default email backend or SMTP settings.

## Out of scope

- Swagger / OpenAPI documentation (phase 09).
- Admin appointment list and admin stats endpoints (phase 09).
- README and final delivery cleanup (phase 10).
- Real payment gateway, SMS, in-app notifications.

## Verification commands

```bash
docker compose exec backend python manage.py check
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend pytest tests/test_tasks.py
docker compose exec backend pytest tests/test_appointments.py
docker compose exec backend pytest
docker compose up -d worker beat
docker compose logs --tail=50 worker beat
```

Run a quick check that the periodic task exists:

```bash
docker compose exec backend python manage.py shell -c "from django_celery_beat.models import PeriodicTask; print(list(PeriodicTask.objects.values_list('name', 'task', 'enabled')))"
```

Confirm no Persian text exists outside `apps/common/messages.py`. Confirm
`apps/appointments/tasks.py` contains the four tasks with the exact names
above, the beat log shows the database scheduler, and the worker connects
without errors.
