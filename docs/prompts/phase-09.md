# Phase 09: OpenAPI / Swagger documentation and admin stats

You are the Builder for a Django/DRF clinic appointment booking system.
Read `REQUIREMENTS.md` first (especially sections 8.7, 11, 12 and 15).
Phases 01-08 are done: the project runs in Docker Compose, and
authentication, businesses, categories, services, scheduling, Jalali helpers,
availability slots, appointments, Redis lock, status transitions, Celery tasks,
emails and auto-cancel are implemented. Do not build README or final delivery
cleanup in this phase.

## Goal

Document every API with `drf-spectacular` at `/api/schema/`, `/api/docs/` and
`/api/redoc/`. Use Persian descriptions and tags, and make JWT Authorize work.
Add the two missing admin endpoints from section 8.7:
`/api/v1/admin/appointments/` and `/api/v1/admin/stats/`.

## Files likely affected

- `config/settings.py` (add `drf_spectacular`, schema class, settings)
- `config/urls.py` (schema, Swagger UI and ReDoc routes)
- `apps/common/messages.py` (Persian Swagger text and any new admin messages)
- `apps/accounts/views.py`
- `apps/businesses/views.py`
- `apps/services/views.py`
- `apps/scheduling/views.py`
- `apps/appointments/views.py` (documentation + two new admin views)
- `apps/appointments/serializers.py` (admin stats serializer)
- `apps/appointments/urls.py` (two new admin routes)
- `tests/test_schema.py` (new)
- `tests/test_admin.py` (new)
- `tests/test_settings.py` (update assertions)

## Requirements to implement

### 1. drf-spectacular configuration

1. Add `drf_spectacular` to `INSTALLED_APPS`.
2. In `REST_FRAMEWORK`, set
   `DEFAULT_SCHEMA_CLASS` to `drf_spectacular.openapi.AutoSchema`.
3. Add `SPECTACULAR_SETTINGS` with:
   - `TITLE`: a Persian system title (constant from `messages.py`);
   - `DESCRIPTION`: a Persian system description (constant from `messages.py`);
   - `VERSION`: `"1.0.0"`;
   - `SERVE_INCLUDE_SCHEMA`: `False`;
   - `SWAGGER_UI_SETTINGS` with `persistAuthorization` set to `True`;
   - no change to the default email or Celery settings.
4. Rely on the built-in `rest_framework_simplejwt` extension for the JWT
   Authorize button. Do not hand-write an authentication extension unless
   needed.
5. Keep the schema endpoint public (no authentication required to view it).

### 2. URLs

In `config/urls.py`, add:

- `path("api/schema/", SpectacularAPIView.as_view(), name="schema")`
- `path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui")`
- `path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc")`

Import the views from `drf_spectacular.views`.

### 3. Persian text rule

All Persian text must stay in `apps/common/messages.py`, including every
Swagger title, description, summary, example label and error description.
Views must import these constants. Do not write Persian literals in views,
serializers, tests or other app code. The Persian-text scan must still show
only `apps/common/messages.py`.

### 4. Documentation on all endpoints

Apply `@extend_schema` to every endpoint (all ViewSets, APIViews and actions).
For each endpoint set at least:

- `tags`: one of `Authentication`, `Business`, `Service`, `Scheduling`,
  `Availability`, `Appointment`, `Admin`;
- `summary` and `description` (Persian, from constants);
- `request` serializer for write endpoints;
- `responses` for success and relevant errors (`400`, `401`, `403`, `404`,
  `409`, `429` as applicable);
- `parameters` using `OpenApiParameter` for non-standard query parameters
  (`date`, `service`, `status`, `include_inactive`, `search`, `category`,
  `kind`, `ordering`, `page`).

Tag mapping:

- accounts endpoints: `Authentication`
- businesses and categories endpoints: `Business`
- services endpoints: `Service`
- working hours, day-offs, blocked times: `Scheduling`
- slots endpoint: `Availability`
- appointment endpoints: `Appointment`
- all `/admin/*` endpoints: `Admin`

For ViewSets, use `@extend_schema_view` for `list`, `retrieve`, `create`,
`update`, `partial_update`, `destroy` and custom actions. Use
`@extend_schema` directly on APIView methods.

Add one `OpenApiExample` for the appointment booking request and response,
using the sample shapes from REQUIREMENTS section 8.5 and 8.6.

### 5. Admin appointment list endpoint

Add `GET /api/v1/admin/appointments/` (admin only):

- Permission: authenticated admin (`IsAdmin`).
- List all appointments, newest first.
- Reuse `AppointmentSerializer`.
- Filters: `status`, `service`, `date` (Jalali, same rule as
  `/api/v1/appointments/`).
- Pagination: default `PageNumberPagination` (page size 20).
- Return 403 for non-admin users.

### 6. Admin stats endpoint

Add `GET /api/v1/admin/stats/` (admin only):

- Permission: authenticated admin (`IsAdmin`).
- Return a JSON object with this exact shape:

```json
{
  "users_count": 0,
  "businesses_by_status": {
    "pending": 0,
    "approved": 0,
    "rejected": 0,
    "inactive": 0
  },
  "appointments_by_status": {
    "PENDING": 0,
    "CONFIRMED": 0,
    "REJECTED": 0,
    "CANCELLED": 0,
    "COMPLETED": 0,
    "NO_SHOW": 0
  },
  "appointments_today": 0
}
```

- `users_count`: total number of users.
- `businesses_by_status`: count of businesses in each status, including zero
  values.
- `appointments_by_status`: count of appointments in each status, including
  zero values.
- `appointments_today`: number of appointments whose `start_time` falls in
  today's Tehran calendar day (all statuses).
- Add an `AdminStatsSerializer` (read-only) to `apps/appointments/serializers.py`
  so the response is documented in the schema.
- Return 403 for non-admin users.

### 7. Tests

Add `tests/test_schema.py`:

1. `GET /api/schema/` returns 200 and JSON with a `paths` object.
2. The schema paths include representative endpoints:
   `/api/v1/auth/login/`, `/api/v1/businesses/`,
   `/api/v1/services/{id}/slots/`, `/api/v1/appointments/`,
   `/api/v1/admin/appointments/` and `/api/v1/admin/stats/`.
3. `components.securitySchemes` contains `jwtAuth`.
4. The union of operation tags contains all required tags:
   `Authentication`, `Business`, `Service`, `Scheduling`, `Availability`,
   `Appointment`, `Admin`.
5. `GET /api/docs/` and `GET /api/redoc/` return 200.

Add `tests/test_admin.py`:

1. Admin can list all appointments at `/api/v1/admin/appointments/`; a
   normal user gets 403.
2. Filters `status`, `service` and `date` (Jalali) work on the admin
   appointment list.
3. Admin stats counts match the created test data, including zero values
   and `appointments_today`.

Update `tests/test_settings.py` to assert `drf_spectacular` is in
`INSTALLED_APPS`.

Use the `locmem`/database patterns already used in the project. Tests must
not contain Persian text.

## Acceptance criteria

- `manage.py check` exits 0.
- `migrate` exits 0 and `makemigrations --check --dry-run` shows no changes.
- `/api/schema/`, `/api/docs/` and `/api/redoc/` return 200.
- The schema contains all section 8 endpoints with Persian summaries and the
  required tags.
- `components.securitySchemes` contains `jwtAuth` and Swagger Authorize works
  with `Bearer <access>`.
- `/api/v1/admin/appointments/` returns all appointments with filters and
  pagination for admins only.
- `/api/v1/admin/stats/` returns correct counts for admins only.
- `generateschema` runs without warnings.
- All tests pass.
- No Persian text exists outside `apps/common/messages.py`.

## Constraints

- Stack: Python 3.12, Django 5.2, DRF, drf-spectacular, PostgreSQL 16,
  Redis 7, Celery 5.
- All views must be class-based. No function-based views.
- All code, names, comments and tests are in English. All user-facing text
  (including Swagger text) is in Persian and lives only in
  `apps/common/messages.py`.
- `jdatetime` is imported only in `apps/common/jalali.py`.
- Use `timezone.now()` and timezone-aware datetimes everywhere.
- Do not edit `REQUIREMENTS.md`.
- Do not add models or migrations in this phase.
- Do not build README or final delivery cleanup (phase 10).

## Out of scope

- README and final delivery cleanup (phase 10).
- Real payment gateway, SMS, in-app notifications.
- New business logic beyond the two admin endpoints above.

## Verification commands

```bash
docker compose exec backend python manage.py check
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python manage.py generateschema --file /tmp/schema.yaml
docker compose exec backend pytest tests/test_schema.py tests/test_admin.py
docker compose exec backend pytest
```

Confirm no Persian text exists outside `apps/common/messages.py`. Confirm
`/api/docs/` shows the Authorize button and all required tags. Confirm the
admin stats response matches the exact shape above.