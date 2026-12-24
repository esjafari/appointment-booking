# Project Plan: Clinic Appointment Booking System

Source of truth: `REQUIREMENTS.md` (v2.0).
Each phase is one reviewable change. A phase starts only after the previous
phase gets a PASS from the Reviewer.

Global code convention: every DRF view is a class-based view (`APIView`,
`GenericAPIView`/generics or `ViewSet`). Function-based views are not allowed.

Global language convention: code, names, comments and tests are in English.
All user-facing text (API messages, emails, site text) is in Persian and is
kept in `apps/common/messages.py` (and email templates if used).

## Phase 01 - Project foundation and Docker environment
- **Goal:** A Django 5.2 project runs in Docker with PostgreSQL, Redis,
  Celery worker, Celery beat and smtp4dev. Settings match the spec.
- **Main deliverables:** `requirements.txt`, `Dockerfile`, `docker-compose.yml`,
  `.env.example`, `manage.py`, `config/` (settings, urls, celery, wsgi, asgi),
  `apps/` package, `pytest.ini`, updated `.gitignore`, `.dockerignore`.
- **Definition of done:** `docker compose up --build` starts all 6 services
  healthy; `manage.py check` and `migrate` pass in the backend container;
  `pytest` runs a settings smoke test; no secrets in Git.

## Phase 02 - Data models, constraints, admin and migrations
- **Goal:** All data models from section 6 exist with the exact fields,
  constraints and indexes, are registered in Django admin, and migrate cleanly.
- **Main deliverables:** Custom `User` + manager (`apps/accounts`),
  `Category` and `Business` (`apps/businesses`), `Service` (`apps/services`),
  `WorkingHour`, `DayOff`, `BlockedTime` (`apps/scheduling`),
  `Appointment` (`apps/appointments`), admin registrations, migrations.
- **Definition of done:** `AUTH_USER_MODEL = "accounts.User"`; migrations
  apply on a fresh DB; constraints (partial unique active appointment, check
  constraints, unique day-off) are in the migrations; admin lists all models;
  tests for model constraints pass.

## Phase 03 - Authentication, JWT, roles and permissions
- **Goal:** Users can register, log in, refresh, log out, view and edit their
  profile, and change password. Role-based permissions are in place.
- **Main deliverables:** `apps/common/messages.py`,
  `apps/accounts/serializers.py`, `views.py`, `urls.py`, `permissions.py`,
  JWT + blacklist config, throttling, admin user-management API
  (`/admin/users/`, `/admin/users/{id}/role/`), `/api/v1/` URL wiring.
- **Definition of done:** All auth endpoints of section 8.1 and admin user
  endpoints of 8.7 work; public register always creates a `customer`;
  validation and auth errors return Persian messages with correct status codes;
  required auth tests pass.

## Phase 04 - Businesses, categories and services API with caching
- **Goal:** Owners manage their businesses and services; admins manage
  categories and approve/reject/deactivate businesses; public users see only
  approved businesses and active services.
- **Main deliverables:** Business/category/service serializers, viewsets,
  object-level permissions, filtering/search/ordering/pagination, admin
  business endpoints (`/admin/businesses/...`), Redis list caches
  (`businesses:list`, `services:list:{business_id}`) with invalidation on
  commit.
- **Definition of done:** All endpoints of 8.2, 8.3 and admin business
  endpoints of 8.7 work; mass-assignment fields are read-only; caches fill and
  clear correctly; required tests pass.

## Phase 05 - Jalali helpers, working hours, days off and blocked times
- **Goal:** Persian calendar conversion works in one module, and owners manage
  weekly working hours, day-offs and blocked times.
- **Main deliverables:** `apps/common/jalali.py` (conversion, validation,
  Iranian weekday), scheduling models' API endpoints (8.4), slot-cache
  invalidation on scheduling changes, admin stats endpoint
  (`/admin/stats/`) may be deferred to phase 09 if it needs appointments.
- **Definition of done:** Invalid Jalali dates return 400; Nowruz and leap-year
  conversions are tested; PUT working hours replaces the full week; overlaps
  and invalid ranges are rejected; object-level permissions hold; cache keys
  `slots:{service_id}:*` are cleared on commit; required tests pass.

## Phase 06 - Availability slots
- **Goal:** `GET /api/v1/services/{id}/slots/?date=YYYY-MM-DD` returns correct
  bookable slots for a Jalali date, cached in Redis.
- **Main deliverables:** Slot calculation service in `apps/appointments/`
  (or `apps/scheduling/`), class-based slots endpoint, serializer with ISO and Jalali
  fields, `slots:{service_id}:{gregorian_date}` cache (TTL 60s).
- **Definition of done:** Slots respect working hours, service duration,
  day-offs, blocked times, active appointments and past times; Tehran local
  day/weekday is used; output offset is `+03:30`; required tests pass.

## Phase 07 - Appointments, Redis lock, concurrency and status transitions
- **Goal:** Users book appointments safely under concurrency; owners and
  admins manage statuses; users pay (simulated) and cancel their appointments.
- **Main deliverables:** `apps/appointments/locks.py` (SET NX EX 10 with
  unique token, token-checked release, TTL), booking service with
  `transaction.atomic()`, `select_for_update()` on the service row, DB unique
  constraint handling to 409, appointment endpoints of 8.6, filters
  (`status`, `service`, `date` Jalali, `page`), slot-cache invalidation.
- **Definition of done:** Double booking returns 409; concurrency test with
  `ThreadPoolExecutor` creates exactly one appointment; lock is released on
  success, conflict and error; all transitions follow section 4.6; required
  tests pass.

## Phase 08 - Celery tasks, emails and auto-cancel schedule
- **Goal:** Booking confirmation, status-change emails, 24-hour reminders and
  automatic cancellation of unpaid appointments run in the background.
- **Main deliverables:** `apps/appointments/tasks.py`, email sending via
  Celery `on_commit` scheduling, reminder task with `eta` and
  `reminder_sent_at` idempotency, periodic `cancel_unpaid_appointment` task
  with `django-celery-beat` schedule (every minute), retry settings.
- **Definition of done:** Auto-cancel only affects expired `PENDING`
  appointments; reminder is sent once and skipped for inactive appointments;
  email failures are logged and do not break booking; tests with `locmem`
  email backend pass.

## Phase 09 - OpenAPI / Swagger documentation and admin stats
- **Goal:** All APIs are documented in Persian at `/api/docs/` with working
  JWT Authorize; admin summary report works.
- **Main deliverables:** `drf-spectacular` config and URLs
  (`/api/schema/`, `/api/docs/`, `/api/redoc/`), `@extend_schema` on all
  endpoints with tags, descriptions, request/response examples and error
  codes, JWT security scheme, `/admin/appointments/` and `/admin/stats/`.
- **Definition of done:** Schema generates with no warnings; all endpoints of
  section 8 appear with Persian descriptions under the specified tags; JWT
  Authorize works; stats counts are correct; required tests pass.

## Phase 10 - Delivery: README, full tests and clean Docker start
- **Goal:** The project is ready to hand over and runs from a clean checkout.
- **Main deliverables:** Full `README.md` with all 16 sections of section 13,
  test coverage of all cases in section 12, `.dockerignore`/cleanup, final
  check of `docker compose up --build` from a fresh volume.
- **Definition of done:** Every acceptance criterion in section 15 is met;
  all section 12 tests pass with `docker compose exec backend pytest`;
  clean `docker compose up --build` starts all services; README commands match
  the real project.
