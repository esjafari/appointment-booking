# Phase 02: Data Models, Constraints, Admin and Migrations

You are the Builder for a Django/DRF clinic appointment booking system.
Read `REQUIREMENTS.md` first. This prompt is self-contained; follow it
exactly. Phase 01 is already done: the project runs in Docker Compose with
PostgreSQL, Redis, Celery and pytest. Do not build APIs in this phase.

## Goal
Add all data models from section 6 of `REQUIREMENTS.md` with the exact
fields, constraints and indexes. Use a custom email-based `User` model.
Register every model in Django admin. Create migrations that apply on a
fresh PostgreSQL database. Add tests for the model rules.

## Files likely affected
- `config/settings.py` (`INSTALLED_APPS`, `AUTH_USER_MODEL`, media settings)
- `requirements.txt` (add `Pillow` for `ImageField`)
- `apps/accounts/__init__.py`, `apps.py`, `models.py`, `managers.py`,
  `admin.py`, `migrations/0001_initial.py`
- `apps/businesses/__init__.py`, `apps.py`, `models.py`, `admin.py`,
  `migrations/0001_initial.py`
- `apps/services/__init__.py`, `apps.py`, `models.py`, `admin.py`,
  `migrations/0001_initial.py`
- `apps/scheduling/__init__.py`, `apps.py`, `models.py`, `admin.py`,
  `migrations/0001_initial.py`
- `apps/appointments/__init__.py`, `apps.py`, `models.py`, `admin.py`,
  `migrations/0001_initial.py`
- `tests/test_models.py`
- `.env.example` (remove the stray `[TEMPLATE]` line noted in the phase 01
  review)
- `.gitignore` (optional: make line endings consistent, as noted in the
  phase 01 review)

## Requirements to implement
Use `BigAutoField` primary keys (project default). Use `TextChoices` for all
choice fields. All datetimes are timezone-aware (`timezone.now`). No Persian
text in code. Field names must be exactly as listed.

### 1. App wiring and settings
- Create Django apps with `AppConfig.name = "apps.accounts"` and similar for
  `apps.businesses`, `apps.services`, `apps.scheduling`, `apps.appointments`.
- Add all five to `INSTALLED_APPS`.
- Set `AUTH_USER_MODEL = "accounts.User"`.
- Set `MEDIA_URL = "media/"` and `MEDIA_ROOT = BASE_DIR / "media"`.
- Add pinned `Pillow` to `requirements.txt` and install it in the image.

### 2. User (`apps/accounts`)
Model `User(AbstractBaseUser, PermissionsMixin)`:
- `email`: `EmailField(unique=True)`; `USERNAME_FIELD = "email"`;
  `REQUIRED_FIELDS = ["full_name"]`.
- `full_name`: `CharField` (max_length 150).
- `phone`: `CharField` (max_length 20, blank=True).
- `role`: `CharField` with choices `customer` (value `"customer"`) and
  `owner` (value `"owner"`), default `"customer"`.
- `is_active` (default True), `is_staff` (default False),
  `is_superuser` (from `PermissionsMixin`).
- `date_joined`: `DateTimeField(default=timezone.now)`.
- `__str__` returns `email`.

Custom manager in `apps/accounts/managers.py`:
- `create_user(email, password=None, **extra_fields)`: requires an email
  (raise `ValueError` if missing), normalizes the email domain, sets the
  password with `set_password`, saves and returns the user. Default role is
  `customer`.
- `create_superuser(email, password=None, **extra_fields)`: forces
  `is_staff=True`, `is_superuser=True`, `is_active=True`, requires a
  password, and calls `create_user`.
- `objects = UserManager()` and `objects` is the default manager.

### 3. Category and Business (`apps/businesses`)
- `Category`: `name` (`CharField(unique=True)`), `is_active`
  (`BooleanField(default=True)`). `__str__` returns `name`.
- `Business`:
  - `owner`: `ForeignKey(settings.AUTH_USER_MODEL, on_delete=PROTECT,
    related_name="businesses")`.
  - `category`: `ForeignKey(Category, on_delete=SET_NULL, null=True,
    blank=True, related_name="businesses")`.
  - `name`: `CharField(max_length=200)`.
  - `kind`: choices `clinic` / `salon`; optional in input with default
    `"clinic"` (`CharField(max_length=20, choices=..., default="clinic",
    blank=True)`).
  - `description`: `TextField`.
  - `address`: `TextField`.
  - `phone`: `CharField(max_length=20)`.
  - `image`: `ImageField(upload_to="businesses/", null=True, blank=True)`.
  - `status`: choices `pending` / `approved` / `rejected` / `inactive`,
    default `"pending"`.
  - `created_at` (`auto_now_add=True`), `updated_at` (`auto_now=True`).
  - An index on `status` named `business_status_idx`.

### 4. Service (`apps/services`)
- `business`: `ForeignKey(Business, on_delete=CASCADE,
  related_name="services")`.
- `name`: `CharField(max_length=200)`.
- `description`: `TextField`.
- `duration_minutes`: `PositiveSmallIntegerField`.
- `price`: `DecimalField(max_digits=10, decimal_places=0)`.
- `is_active`: `BooleanField(default=True)`.
- `created_at` (`auto_now_add=True`), `updated_at` (`auto_now=True`).
- Constraints: `CheckConstraint` `duration_minutes > 0` named
  `service_duration_positive`; `CheckConstraint` `price >= 0` named
  `service_price_non_negative`.

### 5. WorkingHour, DayOff, BlockedTime (`apps/scheduling`)
- `WorkingHour`: `business` (`ForeignKey(Business, on_delete=CASCADE,
  related_name="working_hours")`), `weekday`
  (`PositiveSmallIntegerField`, Iranian week: 0=Saturday ... 6=Friday),
  `start_time` (`TimeField`), `end_time` (`TimeField`).
  - Constraints: weekday between 0 and 6, named `workinghour_weekday_range`;
    `end_time > start_time`, named `workinghour_end_after_start`.
- `DayOff`: `business` (`ForeignKey(Business, on_delete=CASCADE,
  related_name="days_off")`), `date` (`DateField`, stored Gregorian),
  `reason` (`CharField(max_length=255, blank=True)`).
  - `UniqueConstraint(fields=["business", "date"], name="unique_dayoff_per_business_date")`.
- `BlockedTime`: `business` (`ForeignKey(Business, on_delete=CASCADE,
  related_name="blocked_times")`), `start_time` (`DateTimeField`),
  `end_time` (`DateTimeField`), `reason`
  (`CharField(max_length=255, blank=True)`).
  - Constraint: `end_time > start_time`, named
    `blockedtime_end_after_start`.

### 6. Appointment (`apps/appointments`)
- `user`: `ForeignKey(settings.AUTH_USER_MODEL, on_delete=PROTECT,
  related_name="appointments")`.
- `business`: `ForeignKey(Business, on_delete=PROTECT,
  related_name="appointments")`.
- `service`: `ForeignKey(Service, on_delete=PROTECT,
  related_name="appointments")`.
- `start_time`, `end_time`: `DateTimeField`.
- `status`: `TextChoices` with exact values `"PENDING"`, `"CONFIRMED"`,
  `"REJECTED"`, `"CANCELLED"`, `"COMPLETED"`, `"NO_SHOW"`; default
  `"PENDING"`.
- `price`: `DecimalField(max_digits=10, decimal_places=0)` (snapshot).
- `duration_minutes`: `PositiveSmallIntegerField` (snapshot).
- `note`: `TextField(blank=True)`.
- `cancel_reason`: `CharField(max_length=255, blank=True)`.
- `payment_deadline`: `DateTimeField`.
- `reminder_sent_at`: `DateTimeField(null=True, blank=True)`.
- `created_at` (`auto_now_add=True`), `updated_at` (`auto_now=True`).
- Constraints and indexes (use these names):
  - `CheckConstraint` `end_time > start_time` named
    `appointment_end_after_start`.
  - `UniqueConstraint(fields=["service", "start_time"],
    condition=Q(status__in=["PENDING", "CONFIRMED"]),
    name="unique_active_appointment_slot")`.
  - Indexes on `("service", "start_time")` named `appt_service_start_idx`,
    `("user", "start_time")` named `appt_user_start_idx`, and
    `("status", "payment_deadline")` named `appt_status_deadline_idx`.

### 7. Django admin
- Register all eight models in `admin.site`.
- `User`: use a custom `UserAdmin` that works without a `username` field
  (email in `list_display`, search on email and full_name, filter on role
  and is_staff; add/change forms must include `email`, `full_name`, `phone`,
  `role`, `is_active`, `is_staff`, `is_superuser` and password fields).
- Provide useful `list_display` / `list_filter` values for the other models
  (for example `status` for Business and Appointment, `business` for Service
  and scheduling models).

### 8. Migrations
- Generate one initial migration per app with
  `python manage.py makemigrations`.
- `python manage.py makemigrations --check --dry-run` must report no
  missing migrations.
- Migrations must apply cleanly on a fresh database (the database reset for
  tests is enough evidence).

## Acceptance criteria
- `docker compose exec backend python manage.py check` exits 0.
- `docker compose exec backend python manage.py migrate` exits 0 on a fresh
  PostgreSQL database.
- `makemigrations --check --dry-run` exits 0 (no pending model changes).
- All eight models exist with the exact field names, defaults and choices
  listed above.
- All named constraints and indexes exist in the models and in the generated
  migrations.
- All eight models are registered in `admin.site`; the custom user admin
  add page loads with HTTP 200 for a superuser.
- `AUTH_USER_MODEL == "accounts.User"`.
- All model tests below pass with `docker compose exec backend pytest`.

## Required tests
Create `tests/test_models.py`. Use pytest-django (`@pytest.mark.django_db`)
and real database constraints (expect `IntegrityError` with
`pytest.raises(django.db.IntegrityError)` and wrap each save in
`transaction.atomic()` so the test transaction stays usable). Share simple
factory helpers in the test file for creating a user, business and service.
Model tests have no HTTP status code; write "none (model test)".

1. **Customer registration defaults**
   - Input: call `User.objects.create_user(email="c@example.com",
     password="pass12345", full_name="Customer One")`.
   - Action: reload the user.
   - Expected result: `role == "customer"`, `is_staff is False`,
     `is_superuser is False`, `is_active is True`, password is hashed
     (`check_password` is True).
   - Expected status code: none.
2. **Superuser creation**
   - Input: call `User.objects.create_superuser(email="a@example.com",
     password="pass12345", full_name="Admin One")`.
   - Action: reload the user.
   - Expected result: `is_staff is True`, `is_superuser is True`,
     `role == "customer"`.
   - Expected status code: none.
3. **Duplicate email**
   - Input: two users with the same email.
   - Action: save the second user inside `transaction.atomic()`.
   - Expected result: `IntegrityError`.
   - Expected status code: none.
4. **Business defaults and owner protection**
   - Input: a business created without `status`; and a business whose owner
     is deleted.
   - Action: create the business; then call `owner.delete()`.
   - Expected result: `status == "pending"`, `kind == "clinic"`; owner
     deletion raises `ProtectedError`.
   - Expected status code: none.
5. **Service constraints**
   - Input: a service with `duration_minutes=0`; a service with
     `price=Decimal("-1")`.
   - Action: save each inside `transaction.atomic()`.
   - Expected result: each raises `IntegrityError`.
   - Expected status code: none.
6. **WorkingHour constraints**
   - Input: a working hour with `end_time <= start_time`; a working hour with
     `weekday=7`.
   - Action: save each inside `transaction.atomic()`.
   - Expected result: each raises `IntegrityError`.
   - Expected status code: none.
7. **DayOff uniqueness**
   - Input: two `DayOff` rows with the same `(business, date)`.
   - Action: save the second inside `transaction.atomic()`.
   - Expected result: `IntegrityError`.
   - Expected status code: none.
8. **BlockedTime constraint**
   - Input: a blocked time with `end_time <= start_time`.
   - Action: save inside `transaction.atomic()`.
   - Expected result: `IntegrityError`.
   - Expected status code: none.
9. **Appointment time check and PROTECT**
   - Input: an appointment with `end_time <= start_time`; and a valid
     appointment whose service is deleted.
   - Action: save the invalid one; then delete the service of the valid one.
   - Expected result: `IntegrityError`; `ProtectedError`.
   - Expected status code: none.
10. **Active appointment unique constraint**
    - Input: two appointments for the same `(service, start_time)` with
      status `PENDING`; then set the first to `CANCELLED` and create the
      second again; then create a `CONFIRMED` one while the `PENDING` one
      still exists.
    - Action: save each candidate inside `transaction.atomic()`.
    - Expected result: duplicate active rows raise `IntegrityError`; the row
      after cancellation saves; the `CANCELLED` row does not block a new
      active row.
    - Expected status code: none.
11. **Admin registration**
    - Input: `django.contrib.admin.site._registry`.
    - Action: check membership.
    - Expected result: `User`, `Category`, `Business`, `Service`,
      `WorkingHour`, `DayOff`, `BlockedTime`, `Appointment` are all
      registered.
    - Expected status code: none.
    - Add one test with a superuser logged into the Django test client:
      `GET /admin/accounts/user/add/` returns 200.
    - Expected status code: 200.

## Constraints
- Stack: Python 3.12, Django 5.2, DRF, PostgreSQL 16, Redis 7, pytest.
- Do not change phase 01 settings except `INSTALLED_APPS`, `AUTH_USER_MODEL`
  and media settings.
- Use `DecimalField` for money, never float.
- Use English names, comments and code. No Persian text.
- Do not add APIs, serializers, permissions, cache, Celery tasks or business
  logic in this phase.
- Do not edit `REQUIREMENTS.md` or `docs/`.

## Out of scope
- Serializers, views, URLs, permissions, JWT.
- `apps/common/jalali.py` and `apps/common/messages.py` (phase 03/05).
- Slot calculation, booking service, Redis lock, status transition rules.
- Celery tasks and email.
- Swagger documentation.
- Data migrations or seed commands (beyond tests).

## Verification commands
```bash
docker compose up -d
docker compose exec backend python manage.py check
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend pytest tests/test_models.py
docker compose exec backend pytest
docker compose exec backend python manage.py shell -c "from django.contrib import admin; from django.apps import apps; print([m.__name__ for m in apps.get_models()]); print(sorted(admin.site._registry.keys()))"
```
Confirm `.env.example` no longer has the `[TEMPLATE]` line.
