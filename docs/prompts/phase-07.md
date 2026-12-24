# Phase 07: Appointments, Redis lock, concurrency and status transitions

You are the Builder for a Django/DRF clinic appointment booking system.
Read `REQUIREMENTS.md` first. This prompt is self-contained; follow it
exactly. Phases 01-06 are done: the project runs in Docker Compose,
PostgreSQL holds all models, authentication, roles, businesses, categories,
services, scheduling, Jalali helpers and availability slots work with Redis
caching. Do not build Celery tasks, emails, Swagger or admin appointment
endpoints in this phase.

## Goal

Add appointment booking with a Redis lock and database-level protection against
double booking. Add all appointment status actions (pay, cancel, confirm,
reject, complete, no-show) with the allowed transitions from section 4.6.
Add appointment listing and detail with filters. Invalidate the slot cache on
every booking or status change.

## Files likely affected

- `apps/appointments/locks.py` (new)
- `apps/appointments/services.py` (booking + transitions + invalidation)
- `apps/appointments/serializers.py` (appointment serializers)
- `apps/appointments/views.py` (appointment views)
- `apps/appointments/urls.py` (appointment routes)
- `apps/common/messages.py` (new Persian messages)
- `tests/test_appointments.py` (new)
- `apps/appointments/services.py` (slot sort cleanup)

## Requirements to implement

### 0. Cleanup carried over from phase 06 review

1. In `apps/appointments/services.py`, add `.order_by("start_time")` to the
   `WorkingHour.objects.filter(...)` query in `compute_slots` so multi-range
   days return chronological slots. Also sort the final `slots` list by
   `start_time` as a safety net.
2. Keep the English serializer messages as they are (cosmetic; no change
   required).

### 1. Persian messages

Add these constants to `apps/common/messages.py` (Persian text only here):

- `APPOINTMENT_NOT_FOUND = "نوبت پیدا نشد."`
- `SLOT_BEING_BOOKED = "این زمان در حال رزرو است."`
- `APPOINTMENT_SLOT_NOT_AVAILABLE = "زمان انتخاب‌شده قابل رزرو نیست."`
- `APPOINTMENT_START_IN_PAST = "زمان شروع باید در آینده باشد."`
- `INVALID_APPOINTMENT_TRANSITION = "انتقال وضعیت نوبت نامعتبر است."`
- `PAYMENT_DEADLINE_EXPIRED = "مهلت پرداخت تمام شده است."`
- `APPOINTMENT_NOT_PENDING = "نوبت در وضعیت در انتظار پرداخت نیست."`
- `APPOINTMENT_NOT_CONFIRMED = "نوبت تایید نشده است."`
- `CANNOT_CANCEL_APPOINTMENT = "امکان لغو این نوبت وجود ندارد."`
- `CANCEL_REASON_REQUIRED` is not required; reason is optional.

Reuse `PERMISSION_DENIED`, `SERVICE_NOT_FOUND`, `INVALID_JALALI_DATE`.

### 2. Redis lock module (`apps/appointments/locks.py`)

Implement a small, testable lock helper.

- Read the Redis URL from `django.conf.settings.REDIS_LOCK_URL` at call
  time (do not cache it at import time).
- Lock key: `lock:appointment:{service_id}:{start_time_utc_iso}` where
  `start_time_utc_iso` is the aware UTC datetime ISO string (for example
  `2026-12-22T05:30:00+00:00`).
- Method: `SET key token NX EX 10`. Token is a unique random string per
  request (use `uuid.uuid4()`).
- Release only when the stored value equals the token (use a Lua
  compare-and-delete script or `redis.lock` with owner token).
- TTL is 10 seconds.
- Expose:
  - `acquire_lock(service_id, start_time_utc) -> (client, key, token)` where
    a failed acquire returns `(None, None, None)`.
  - `release_lock(client, key, token) -> None`.
  - A context manager `appointment_lock(service_id, start_time_utc)` that
    yields `(client, key, token)` and raises a custom exception or returns
    `False` on failure. Acquire failure must be detectable by the caller.

The Builder chooses the exact API, but it must be usable as:

```python
with appointment_lock(service_id, start_utc) as lock:
    if not lock.acquired:
        # return 409
```

or equivalent. Keep it simple and testable with fakeredis by allowing the
Redis client to be injected or by reading settings.

### 3. Booking service

Extend `apps/appointments/services.py` with a booking function. Logic lives
in the service layer, not in views.

`book_appointment(user, service, start_time, note="")`:

1. Validate the service is active and its business is approved. Otherwise
   raise a not-found error (`SERVICE_NOT_FOUND`, 404).
2. `start_time` must be an aware datetime in the future. If
   `start_time <= now`, raise 400 `APPOINTMENT_START_IN_PAST`.
3. Compute `end_time = start_time + service.duration_minutes`.
4. Verify the requested `start_time` is a bookable slot for that service on
   the Tehran date of `start_time`. Use `compute_slots(service, jalali_date)`
   where `jalali_date` is the Jalali string of the Tehran date. If the
   slot is not present, raise 400 `APPOINTMENT_SLOT_NOT_AVAILABLE`.
5. Acquire the Redis lock for `(service.id, start_time in UTC)`. If it
   cannot be acquired, raise 409 `SLOT_BEING_BOOKED`.
6. Inside the lock, run `transaction.atomic()`:
   a. `select_for_update()` on the `Service` row.
   b. Re-check that no active appointment (`PENDING` or `CONFIRMED`)
      overlaps the requested range for that service. If one exists, raise
      409 `SLOT_BEING_BOOKED`.
   c. Create the `Appointment`:
      - `user=user`, `business=service.business`, `service=service`
      - `start_time=start_time`, `end_time=end_time`
      - `status=PENDING`
      - `price=service.price` (snapshot)
      - `duration_minutes=service.duration_minutes` (snapshot)
      - `note=note`
      - `payment_deadline=now + 15 minutes`
   d. Catch `IntegrityError` from the unique constraint and convert it to
      409 `SLOT_BEING_BOOKED`.
7. Release the lock in a `finally` block (success, conflict or error).
8. After a successful commit, invalidate the slot cache for that service and
   Tehran date: delete key `slots:{service.id}:{gregorian_date}` (and rely
   on the existing pattern `slots:{service.id}:*` if needed). Use
   `transaction.on_commit`.

Return the created appointment.

Notes:
- `note` max length is not strictly enforced by the model; keep it as
  provided.
- Use `timezone.now()` for "now".
- Lock release must happen even if the transaction raises.

### 4. Status transitions

Implement transition helpers in the service layer (or views). Allowed
transitions per section 4.6:

- `PENDING -> CONFIRMED`: via pay (user) or confirm (owner/admin).
- `PENDING -> CANCELLED`: via cancel (user/owner/admin) or auto-cancel
  (phase 08).
- `PENDING -> REJECTED`: via reject (owner/admin).
- `CONFIRMED -> CANCELLED`: via cancel before start time.
- `CONFIRMED -> COMPLETED`: via complete (owner/admin).
- `CONFIRMED -> NO_SHOW`: via no-show (owner/admin).

Any other transition returns 400 `INVALID_APPOINTMENT_TRANSITION`.

Actions:

**Pay** (`pay_appointment(appointment, user)`):
- Only the appointment owner.
- Status must be `PENDING`.
- `now` must be before `payment_deadline`. Otherwise 400
  `PAYMENT_DEADLINE_EXPIRED`.
- Set status to `CONFIRMED`.
- Invalidate slot cache for the appointment's service and date.

**Cancel** (`cancel_appointment(appointment, user, cancel_reason="")`):
- Allowed actors: appointment owner, owner of the business, admin.
- Status must be `PENDING` or `CONFIRMED`.
- For `CONFIRMED`, `start_time` must be in the future. For `PENDING`,
  cancellation is allowed (payment not done). In both cases, if
  `start_time <= now`, return 400 `CANNOT_CANCEL_APPOINTMENT`.
- Set status to `CANCELLED`, store `cancel_reason`.
- Invalidate slot cache.

**Confirm** (`confirm_appointment(appointment, actor)`):
- Actor must be owner of the business or admin.
- Status must be `PENDING` -> `CONFIRMED`.
- Invalidate slot cache.

**Reject** (`reject_appointment(appointment, actor, reason="")`):
- Actor must be owner of the business or admin.
- Status must be `PENDING` -> `REJECTED`, store `cancel_reason=reason`.
- Invalidate slot cache.

**Complete** (`complete_appointment(appointment, actor)`):
- Actor must be owner of the business or admin.
- Status must be `CONFIRMED` -> `COMPLETED`.
- Invalidate slot cache.

**No-show** (`no_show_appointment(appointment, actor)`):
- Actor must be owner of the business or admin.
- Status must be `CONFIRMED` -> `NO_SHOW`.
- Invalidate slot cache.

Permission checks that fail raise 403 `PERMISSION_DENIED`.

### 5. Serializers (`apps/appointments/serializers.py`)

Add an `AppointmentSerializer` (plain `Serializer`, not ModelSerializer) with
these read-only output fields:

- `id`, `user` (id), `business` (id), `service` (id)
- `status`
- `price`, `duration_minutes`
- `start_time`, `end_time` (ISO 8601, offset +03:30)
- `start_time_jalali`, `end_time_jalali` (format `YYYY-MM-DD HH:MM`)
- `date_jalali` (format `YYYY-MM-DD` of the Tehran date)
- `payment_deadline` (ISO 8601)
- `note`, `cancel_reason`
- `reminder_sent_at` (nullable, ISO 8601)
- `created_at`, `updated_at`

Add an `AppointmentCreateSerializer` for input validation:
- `service` (integer, required)
- `start_time` (datetime, required, ISO 8601)
- `note` (string, optional, allow blank)

Keep `SlotSerializer` from phase 06.

### 6. Views (all class-based)

`apps/appointments/views.py`:

- `AppointmentListCreateView(APIView)`:
  - `GET`: requires authentication. Returns paginated list.
    - customer: own appointments.
    - owner: appointments whose business.owner == user.
    - admin: all appointments.
    - Filters from query params: `status`, `service`, `date` (Jalali).
      `date` filters appointments whose `start_time` falls in that Tehran
      day.
    - Use default pagination (`PageNumberPagination`). Return the standard
      paginated shape (`count`, `next`, `previous`, `results`) so hidden
      tests that read `results` or the bare list both work.
  - `POST`: requires authentication. Validate with
    `AppointmentCreateSerializer`. Resolve the service (404 if missing or
    inactive/non-approved business). Call `book_appointment`. Return 201
    with `AppointmentSerializer` data. Map service errors to the correct
    status codes.

- `AppointmentDetailView(APIView)`:
  - `GET`: requires authentication. Object-level access: appointment owner,
    owner of the business, or admin. Otherwise 403. Return serialized
    appointment.

- Action views (each `APIView`, `POST` method):
  - `AppointmentPayView`
  - `AppointmentCancelView` (accepts optional `cancel_reason` in body)
  - `AppointmentConfirmView`
  - `AppointmentRejectView` (accepts optional `reason` in body)
  - `AppointmentCompleteView`
  - `AppointmentNoShowView`

  Each resolves the appointment (404 if missing), checks permissions, calls
  the transition, returns the updated serialized appointment with 200. Map
  transition errors to 400/403/409.

Permission handling:
- Use `IsAuthenticated` for all appointment endpoints.
- Object-level checks inside the view (owner of appointment, business owner,
  admin). Reuse `apps.accounts.permissions.IsAdmin` where helpful.

### 7. URL wiring

Update `apps/appointments/urls.py` to keep the slots route and add:

```
path("appointments/", AppointmentListCreateView.as_view(), name="appointment-list"),
path("appointments/<int:pk>/", AppointmentDetailView.as_view(), name="appointment-detail"),
path("appointments/<int:pk>/pay/", AppointmentPayView.as_view(), name="appointment-pay"),
path("appointments/<int:pk>/cancel/", AppointmentCancelView.as_view(), name="appointment-cancel"),
path("appointments/<int:pk>/confirm/", AppointmentConfirmView.as_view(), name="appointment-confirm"),
path("appointments/<int:pk>/reject/", AppointmentRejectView.as_view(), name="appointment-reject"),
path("appointments/<int:pk>/complete/", AppointmentCompleteView.as_view(), name="appointment-complete"),
path("appointments/<int:pk>/no-show/", AppointmentNoShowView.as_view(), name="appointment-no-show"),
```

`config/urls.py` already includes appointments urls.

### 8. Slot cache invalidation

On every successful booking, pay, cancel, confirm, reject, complete and
no-show, invalidate the slot cache for the affected service and Tehran date:
delete `slots:{service_id}:{gregorian_date}` and, to be safe, run
`cache.delete_pattern("slots:{service_id}:*")`. Schedule invalidation with
`transaction.on_commit` so it runs after commit.

Reuse the existing pattern from `apps/scheduling/views.py`
(`_invalidate_slot_cache` / `_schedule_invalidation`).

### 9. Concurrency requirements

- Acquire the Redis lock before any database check.
- Use `transaction.atomic()` and `select_for_update()` on the service row
  inside the lock.
- Re-check for overlapping active appointments inside the transaction.
- Convert `IntegrityError` from the unique constraint into 409
  `SLOT_BEING_BOOKED`.
- Release the lock in `finally` for success, conflict and error paths.
- The concurrency test (ThreadPoolExecutor, 2+ threads) must create exactly
  one appointment.

### 10. Tests (`tests/test_appointments.py`)

Use pytest-django and DRF APIClient. Share fixtures with existing tests.
Cover at least:

1. Booking a valid slot returns 201, status `PENDING`, and
   `payment_deadline` about 15 minutes after creation.
2. Booking the same slot twice returns 409 on the second request.
3. Concurrency: two threads booking the same slot create exactly one
   appointment (use `ThreadPoolExecutor`).
4. Lock is released after success and after conflict (assert the lock key is
   gone).
5. Pay transitions `PENDING -> CONFIRMED`; paying after the deadline
   returns 400.
6. Cancel by the owner before start time succeeds; cancel after start time
   returns 400.
7. Confirm, reject, complete and no-show transitions work; an invalid
   transition (for example `COMPLETED -> PENDING`) returns 400.
8. List filters: `status`, `service`, `date` (Jalali) return the correct
   subset.
9. Permissions: customer sees only own appointments; owner sees only
   business appointments; admin sees all.
10. Slot cache is invalidated after booking (the cached slot list is cleared
    or recomputed).
11. Booking a non-bookable or past `start_time` returns 400.
12. Booking for an unknown/inactive service or non-approved business
    returns 404.

Test the lock module with fakeredis or by patching `redis.from_url`.

## Acceptance criteria

- `manage.py check` exits 0.
- `migrate` exits 0.
- `makemigrations --check --dry-run` exits 0.
- Booking returns 201 and `PENDING`.
- Double booking returns 409.
- Concurrency test creates exactly one appointment.
- Lock is released on success, conflict and error.
- All status transitions follow section 4.6; invalid transitions return 400.
- Pay works only before the deadline.
- Cancel rules enforced.
- Filters and permissions work.
- Slot cache invalidated on booking and status changes.
- No Persian text outside `apps/common/messages.py`.
- All views are class-based.

## Constraints

- Stack: Python 3.12, Django 5.2, DRF, PostgreSQL 16, Redis 7, pytest.
- All views must be class-based. No function-based views.
- All code, names, comments and tests in English. All user-facing text in
  Persian only in `apps/common/messages.py`.
- `jdatetime` imported only in `apps/common/jalali.py`.
- Do not add Celery tasks, emails, Swagger or admin appointment endpoints.
- Do not edit `REQUIREMENTS.md`.

## Out of scope

- Celery tasks and emails (phase 08).
- Reminder scheduling and auto-cancel (phase 08).
- Swagger / OpenAPI documentation (phase 09).
- Admin appointments and stats endpoints (phase 09).

## Verification commands

```bash
docker compose exec backend python manage.py check
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend pytest tests/test_appointments.py
docker compose exec backend pytest
```

Confirm no Persian text exists outside `apps/common/messages.py`. Confirm all
views are class-based. Confirm `apps/appointments/locks.py` exists and is
testable.