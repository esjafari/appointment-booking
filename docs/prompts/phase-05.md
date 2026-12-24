# Phase 05: Jalali helpers, working hours, days off and blocked times

You are the Builder for a Django/DRF clinic appointment booking system.
Read `REQUIREMENTS.md` first. This prompt is self-contained; follow it
exactly. Phases 01-04 are done: the project runs in Docker Compose,
PostgreSQL holds all models, authentication, roles, businesses, categories
and services work with Redis caching. Do not build availability slots,
appointments, Redis locks, Celery or Swagger features in this phase.

## Goal

Add Persian calendar helpers in one module. Add owner-facing and public APIs
for weekly working hours, day-offs and blocked times. Invalidate the slot
cache keys of every service of the affected business when scheduling data
changes. Keep every view class-based.

## Files likely affected

- `apps/common/jalali.py` (new)
- `apps/common/messages.py` (new constants)
- `apps/scheduling/serializers.py` (new)
- `apps/scheduling/views.py` (new)
- `apps/scheduling/urls.py` (new)
- `apps/scheduling/permissions.py` (new, optional)
- `config/urls.py` (include scheduling routes)
- `apps/services/views.py` (carry-over fixes)
- `tests/test_jalali.py` and/or `tests/test_scheduling.py` (new)

## Requirements to implement

### 0. Cleanup carried over from phase 04 review

1. In `apps/services/views.py`, `perform_create`: raise
   `PermissionDenied(detail=PERMISSION_DENIED)` instead of `PermissionDenied()`,
   and import `PERMISSION_DENIED` from `apps.common.messages`.
2. In `apps/services/views.py`, `_is_cacheable`: return `False` when
   `request.query_params.get("ordering")` is present.

### 1. Persian messages

Add these constants to `apps/common/messages.py` (Persian values):

- `INVALID_JALALI_DATE`
- `INVALID_TIME_RANGE`
- `WORKING_HOURS_OVERLAP`
- `DAY_OFF_NOT_FOUND`
- `BLOCKED_TIME_NOT_FOUND`
- `DAY_OFF_ALREADY_EXISTS`
- `BUSINESS_NOT_FOUND` (already exists; reuse)

No Persian text may appear outside `apps/common/messages.py`.

### 2. Jalali helpers (`apps/common/jalali.py`)

All date conversion lives here. No other module may import `jdatetime`
directly. Use `zoneinfo.ZoneInfo("Asia/Tehran")`.

Public functions (implement exactly these names; tests import them):

- `TEHRAN = ZoneInfo("Asia/Tehran")`
- `parse_jalali_date(value)`:
  - Accept a string `"YYYY-MM-DD"` with ASCII digits only.
  - Reject Persian/Arabic digits and any non-ASCII digit (raise `ValueError`).
  - Validate year/month/day with `jdatetime`; raise `ValueError` on invalid
    (e.g. `1405-13-40`, `1404-12-30` in a non-leap year).
  - Return a `datetime.date` (Gregorian).
- `format_jalali_date(value)`:
  - Accept a `date` or `datetime` (Gregorian). If a datetime, use its date.
  - Return `"YYYY-MM-DD"` Jalali string.
- `format_jalali_datetime(value)`:
  - Accept an aware datetime. Convert to Tehran time. Return
    `"YYYY-MM-DD HH:MM"` Jalali string.
- `to_tehran_date(value)`:
  - Accept an aware datetime. Return its Tehran local `date`.
- `iranian_weekday(value)`:
  - Accept a `date` or an aware `datetime`. If datetime, convert to Tehran
    date first. Return int 0..6 where 0 = Saturday ... 6 = Friday.
  - Formula: `(python_weekday + 2) % 7` where python weekday is Monday=0.

Also provide aliases for compatibility:
- `jalali_to_gregorian = parse_jalali_date`
- `gregorian_to_jalali = format_jalali_date`

Rules:
- `jdatetime` is imported only in this module.
- All returned dates/datetimes are naive date or aware datetime as specified;
  never return timezone-naive datetimes.

### 3. Permissions for scheduling

Reuse `IsOwner`, `IsOwnerOrAdmin`, `IsAdmin` from `apps.accounts.permissions`.
Object-level access:
- Working hours / day-offs / blocked times belong to a business.
- GET endpoints are public.
- PUT/POST/DELETE require the current user to be the business owner or staff.
- Anonymous users are handled safely.

Implement a helper to load the business by pk and check ownership; return 404
(`BUSINESS_NOT_FOUND`) if the business does not exist.

### 4. Working hours endpoints

Routes:
- `GET /api/v1/businesses/{business_id}/working-hours/` (public)
- `PUT /api/v1/businesses/{business_id}/working-hours/` (owner or admin)

Behavior:
- GET returns all working hours of that business as a JSON object:
  `{"working_hours": [{"weekday": int, "start_time": "HH:MM:SS", "end_time": "HH:MM:SS"}, ...]}`
  ordered by `weekday`, then `start_time`.
- PUT replaces all working hours of that business with the provided list.
  Request body: `{"working_hours": [ {"weekday": int, "start_time": "HH:MM", "end_time": "HH:MM"}, ... ]}`.
  A bare JSON array is also accepted as the request body.
- Validate each range: `weekday` in 0..6; `end_time` after `start_time`.
  Reject with 400 (`INVALID_TIME_RANGE`) otherwise.
- Reject overlapping ranges on the same weekday with 400
  (`WORKING_HOURS_OVERLAP`).
- On success, delete all existing working hours for the business and create
  the new set, inside a transaction.
- After commit, clear slot cache keys for every service of that business:
  `slots:{service_id}:*` for each service via `cache.delete_pattern`.
- Return 200 with the new list in the same shape as GET.

### 5. Day-off endpoints

Routes:
- `GET /api/v1/businesses/{business_id}/days-off/` (public)
- `POST /api/v1/businesses/{business_id}/days-off/` (owner or admin)
- `DELETE /api/v1/days-off/{id}/` (owner or admin of that business)

Behavior:
- GET returns list of day-offs:
  a list of objects `[{"id": int, "date": "YYYY-MM-DD" (Gregorian),
  "date_jalali": "YYYY-MM-DD" (Jalali), "reason": str}, ...]`, or a
  paginated object with a `results` key. Ordered by `date`.
- POST body: `{"date": "YYYY-MM-DD" (Jalali), "reason": "..." (optional)}`.
  Convert Jalali to Gregorian. Invalid Jalali date -> 400
  (`INVALID_JALALI_DATE`).
  Duplicate `(business, date)` -> 400 (`DAY_OFF_ALREADY_EXISTS`).
  Return 201 with the created object (include `date_jalali`).
- DELETE sets no status change; removes the row. Return 204.
  Not found -> 404 (`DAY_OFF_NOT_FOUND`).
- Object-level: only owner or staff may POST/DELETE. Others get 403.
- After commit (create or delete), clear slot cache keys for every service
  of that business.

### 6. Blocked-time endpoints

Routes:
- `GET /api/v1/businesses/{business_id}/blocked-times/` (public)
- `POST /api/v1/businesses/{business_id}/blocked-times/` (owner or admin)
- `DELETE /api/v1/blocked-times/{id}/` (owner or admin of that business)

Behavior:
- GET returns list of blocked times:
  `[{"id": int, "start_time": "ISO 8601", "end_time": "ISO 8601", "reason": str}, ...]`
  ordered by `start_time`.
- POST body: `{"start_time": "ISO 8601", "end_time": "ISO 8601", "reason": "..." (optional)}`.
  Validate `end_time` after `start_time` -> 400 (`INVALID_TIME_RANGE`).
  Return 201.
- DELETE removes the row. Return 204. Not found -> 404 (`BLOCKED_TIME_NOT_FOUND`).
- Object-level: only owner or staff may POST/DELETE. Others get 403.
- After commit (create or delete), clear slot cache keys for every service
  of that business.

### 7. Slot cache invalidation

Implement a helper in `apps/scheduling/views.py` (or a small module) that,
given a business, iterates `Service.objects.filter(business=business)` and
calls `cache.delete_pattern(f"slots:{service.pk}:*")` for each, inside
`transaction.on_commit`. Use `django.core.cache.cache`.

Note: `cache.delete_pattern` is provided by django-redis. Tests may assert
that after a scheduling change, keys `slots:{service_id}:*` are gone.

### 8. Serializers

Create `apps/scheduling/serializers.py`:
- `WorkingHourSerializer` (ModelSerializer): fields `weekday`, `start_time`,
  `end_time`. Validate `weekday` range and `end_time > start_time`.
- `DayOffSerializer` (ModelSerializer): fields `id`, `date`, `date_jalali`,
  `reason`. `id` and `date_jalali` read-only. `date` input accepts Jalali
  string? Better: handle conversion in the view. Serializer `date` field is a
  `DateField` (Gregorian) for storage; view converts input. Or use a
  `CharField` input. Simpler: view converts Jalali input to Gregorian date
  before serializer validation; serializer treats `date` as a normal
  `DateField`. For output, add `date_jalali` as a `SerializerMethodField`.
- `BlockedTimeSerializer` (ModelSerializer): fields `id`, `start_time`,
  `end_time`, `reason`. Validate `end_time > start_time`.

### 9. URL wiring

Create `apps/scheduling/urls.py` and include it in `config/urls.py` under
`/api/v1/`. Routes:
- `businesses/<int:business_pk>/working-hours/`
- `businesses/<int:business_pk>/days-off/`
- `days-off/<int:pk>/` (delete)
- `businesses/<int:business_pk>/blocked-times/`
- `blocked-times/<int:pk>/` (delete)

Use class-based views (`APIView` or generics). No function-based views.

### 10. Admin stats endpoint

Deferred to phase 09 (needs appointments). Do not implement in this phase.

## Acceptance criteria

- `docker compose exec backend python manage.py check` exits 0.
- `migrate` exits 0.
- `makemigrations --check --dry-run` exits 0.
- `parse_jalali_date` / `format_jalali_date` round-trip for Nowruz and
  leap-year dates; invalid dates raise `ValueError`.
- Persian digits in Jalali input are rejected.
- Iranian weekday mapping correct; Tehran local day used.
- `GET /api/v1/businesses/{id}/working-hours/` returns stored ranges.
- `PUT` replaces the full week; overlapping or invalid ranges return 400.
- Day-off create with Jalali date works; duplicate returns 400; delete works.
- Blocked-time create/delete work; invalid range returns 400.
- Public GETs work; non-owner writes return 403.
- Slot cache keys `slots:{service_id}:*` cleared on commit after scheduling
  change.
- All required tests pass.
- No Persian text outside `apps/common/messages.py`.

## Required tests

Create `tests/test_jalali.py` and `tests/test_scheduling.py`. Use
pytest-django and DRF's APIClient. Share fixtures like test_businesses.py.

Jalali tests:
1. Round-trip conversion for a normal date, Nowruz boundary (29 Esfand ->
   1 Farvardin) and leap year 1403 (1403-12-30 valid).
2. Invalid dates raise `ValueError`: `1405-13-40`, `1404-12-30` (non-leap),
   Persian digits.
3. `iranian_weekday` mapping: Saturday=0 ... Friday=6; Tehran local day for a
   late UTC time.
4. `format_jalali_datetime` produces `"YYYY-MM-DD HH:MM"`.

Scheduling tests:
5. Working hours: PUT full week, GET returns them; PUT again replaces (old
   ranges gone).
6. Overlapping ranges on same weekday -> 400.
7. Invalid range (end <= start) -> 400.
8. Object-level: other owner PUT -> 403/404; customer -> 403; public GET 200.
9. Day-off: create with Jalali date; appears in GET with `date_jalali`;
   duplicate -> 400; delete -> 204; invalid date -> 400.
10. Blocked-time: create with ISO; invalid range -> 400; delete -> 204.
11. Cache invalidation: seed `slots:{service_id}:1` key; after working-hour
    PUT (or day-off/blocked change), key is gone.

## Constraints

- Stack: Python 3.12, Django 5.2, DRF, PostgreSQL 16, Redis 7, pytest.
- All views must be class-based. No function-based views.
- All code, names, comments and tests in English. All user-facing text in
  Persian only in `apps/common/messages.py`.
- Do not add availability slots, appointments, Redis locks, Celery or Swagger.
- Do not edit `REQUIREMENTS.md`.
- Use `transaction.on_commit` for cache invalidation.
- `jdatetime` imported only in `apps/common/jalali.py`.

## Out of scope

- Availability slots (phase 06).
- Appointments, Redis locks, concurrency (phase 07).
- Celery tasks and emails (phase 08).
- Swagger / OpenAPI documentation (phase 09).
- Admin appointments and stats endpoints (phase 09).

## Verification commands

```bash
docker compose exec backend python manage.py check
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend pytest tests/test_jalali.py tests/test_scheduling.py
docker compose exec backend pytest
```

Confirm no Persian text exists outside `apps/common/messages.py`. Confirm all
views are class-based.