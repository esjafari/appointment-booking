# Phase 06: Availability slots

You are the Builder for a Django/DRF clinic appointment booking system.
Read `REQUIREMENTS.md` first. This prompt is self-contained; follow it
exactly. Phases 01-05 are done: the project runs in Docker Compose,
PostgreSQL holds all models, authentication, roles, businesses, categories,
services, scheduling and Jalali helpers work with Redis caching. Do not build
appointments booking, Redis locks, Celery or Swagger features in this phase.

## Goal

Add a public endpoint that returns bookable time slots for one service on one
Jalali date. Add a slot calculation service. Cache the result in Redis for
60 seconds. Fix the small scheduling issues listed in the phase 05 review.

## Files likely affected

- `apps/appointments/services.py` (new)
- `apps/appointments/serializers.py` (new)
- `apps/appointments/views.py` (new)
- `apps/appointments/urls.py` (new)
- `apps/scheduling/views.py` (carry-over cleanup)
- `config/urls.py` (include appointments routes)
- `tests/test_slots.py` (new)

## Requirements to implement

### 0. Cleanup carried over from phase 05 review

1. In `apps/scheduling/views.py`, guard `get_permissions` against
   `self.request is None` in `WorkingHoursView`, `DayOffListCreateView` and
   `BlockedTimeListCreateView`. Use
   `if self.request is not None and self.request.method == "GET"`.
2. Remove the dead `get_permissions_for` method from `WorkingHoursView`.
3. In `WorkingHoursView.put`, use `raw.get("working_hours") or []` so a
   null value does not crash.

### 1. Slot calculation service

Create `apps/appointments/services.py` with a function that computes slots.
Use `apps/common/jalali.py` for all date logic. Use `zoneinfo` only via the
Jalali module (do not import `jdatetime` elsewhere).

Input: a `Service` instance and a Jalali date string.

Steps for one Gregorian date (from the Jalali input):
1. Return an empty list if the service is inactive or its business is not
   approved or is inactive.
2. Return an empty list if the date is a `DayOff` for that business.
3. Get `WorkingHour` rows for that business and the Iranian weekday of the
   date. If none, return an empty list.
4. For each working hour range, build candidate slots:
   - Start at the working hour start time.
   - Step by `service.duration_minutes`.
   - Each slot must fit fully inside the working hour range.
5. Convert working hour times to aware datetimes in `Asia/Tehran` on the
   Gregorian date.
6. Remove a slot if it overlaps any `BlockedTime` of that business.
7. Remove a slot if it overlaps any active appointment (`PENDING` or
   `CONFIRMED`) of that service.
8. Remove a slot if its start time is less than or equal to the current
   time.
9. Blocked times and appointments are matched by datetime, not by date only.
   Filter appointments to the same Tehran day when possible.
10. Return a list of dicts with aware datetimes:
    `start_time`, `end_time` (Tehran-aware), plus their Jalali strings
    `start_time_jalali`, `end_time_jalali`.

Overlap rule: two ranges overlap when
`slot_start < other_end and other_start < slot_end`.

### 2. Endpoint

Route (public, no authentication):
`GET /api/v1/services/{service_id}/slots/?date=YYYY-MM-DD`

- `date` is a Jalali date. Missing or invalid -> 400 with
  `INVALID_JALALI_DATE`.
- Unknown, inactive or non-bookable service -> 404 with `SERVICE_NOT_FOUND`.
- Past Jalali dates are allowed and return 200 with an empty `slots` list.
- Response shape:
  ```json
  {
    "service_id": 5,
    "date": "2026-12-22",
    "date_jalali": "1405-10-01",
    "slots": [
      {
        "start_time": "2026-12-22T09:00:00+03:30",
        "end_time": "2026-12-22T09:30:00+03:30",
        "start_time_jalali": "1405-10-01 09:00",
        "end_time_jalali": "1405-10-01 09:30"
      }
    ]
  }
  ```
  `date` is the Gregorian ISO date. `date_jalali` is the input Jalali date.
- Each datetime uses offset `+03:30`.
- Use a class-based view. No function-based views.

### 3. Serializer

Create `apps/appointments/serializers.py` with a `SlotSerializer`
(ModelSerializer is not required; use a plain Serializer) with fields:
`start_time`, `end_time`, `start_time_jalali`, `end_time_jalali`.

### 4. Caching

- Cache key: `slots:{service_id}:{gregorian_date}`.
- TTL: 60 seconds.
- Store the computed slot list (or full response data) under that key.
- On a cache hit, return the cached data without recomputing.
- Do not cache invalid requests (bad date, missing service).
- Phase 05 already clears `slots:{service_id}:*` on scheduling changes.
  Keep that behavior. Do not add appointment-based invalidation in this
  phase (phase 07).

### 5. URL wiring

Create `apps/appointments/urls.py` and include it in `config/urls.py`
under `/api/v1/`. Route:
`services/<int:service_pk>/slots/`

### 6. Messages

Reuse existing constants. No new Persian messages are required. If a new
constant is needed, add it to `apps/common/messages.py`.

## Acceptance criteria

- `manage.py check` exits 0.
- `migrate` exits 0.
- `makemigrations --check --dry-run` exits 0.
- Valid date returns slots with correct count, duration and times.
- Day-off returns an empty list.
- Blocked time removes overlapping slots.
- Active appointment removes its slot.
- Past times are removed.
- Invalid Jalali date returns 400.
- Unknown or inactive service returns 404.
- Output datetimes use `+03:30` and include Jalali fields.
- Cache key `slots:{service_id}:{gregorian_date}` is set after a GET.
- No Persian text outside `apps/common/messages.py`.
- All views are class-based.

## Required tests

Create `tests/test_slots.py`. Use pytest-django and DRF's APIClient. Share
fixtures like `tests/test_scheduling.py`.

1. Slots are generated from working hours and service duration.
2. A day-off returns an empty list.
3. A blocked time removes overlapping slots.
4. An active appointment removes its slot.
5. Past slot times are removed.
6. Invalid Jalali date returns 400.
7. Unknown service returns 404.
8. Response includes `start_time`, `end_time`, `start_time_jalali`,
   `end_time_jalali` and `+03:30` offset.
9. Cache key is set after GET.
10. Tehran weekday is used (a date whose weekday differs by timezone).

## Constraints

- Stack: Python 3.12, Django 5.2, DRF, PostgreSQL 16, Redis 7, pytest.
- All views must be class-based. No function-based views.
- All code, names, comments and tests in English. All user-facing text in
  Persian only in `apps/common/messages.py`.
- Do not add appointments booking, Redis locks, Celery or Swagger.
- Do not edit `REQUIREMENTS.md`.
- `jdatetime` imported only in `apps/common/jalali.py`.

## Out of scope

- Appointment booking and status transitions (phase 07).
- Redis locks and concurrency (phase 07).
- Celery tasks and emails (phase 08).
- Swagger / OpenAPI documentation (phase 09).
- Admin appointments and stats endpoints (phase 09).

## Verification commands

```bash
docker compose exec backend python manage.py check
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend pytest tests/test_slots.py
docker compose exec backend pytest
```

Confirm no Persian text exists outside `apps/common/messages.py`. Confirm all
views are class-based.