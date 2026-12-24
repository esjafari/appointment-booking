# Phase 04: Businesses, Categories and Services API with Caching

You are the Builder for a Django/DRF clinic appointment booking system.
Read `REQUIREMENTS.md` first. This prompt is self-contained; follow it
exactly. Phases 01-03 are done: the project runs in Docker Compose,
PostgreSQL holds all models, authentication and roles work. Do not build
scheduling, availability, appointment or Celery features in this phase.

## Goal

Add the public and owner-facing APIs for businesses, categories and
services. Add admin endpoints for listing and approving, rejecting or
deactivating businesses. Add Redis list caches for the business list and
per-business service list, with invalidation after commit. Keep every view
class-based.

## Files likely affected

- `apps/businesses/serializers.py`, `views.py`, `urls.py`, `permissions.py`,
  `filters.py` (optional)
- `apps/services/serializers.py`, `views.py`, `urls.py`, `permissions.py`
- `apps/common/messages.py` (new constants)
- `config/urls.py` (include business and service routes)
- `tests/test_businesses.py`
- `.env.example` (remove stray `[TEMPLATE]` line and normalize to LF if
  still present; carried over)

## Requirements to implement

### 1. Persian messages

Add these constants to `apps/common/messages.py` (Persian values):

- `BUSINESS_NOT_FOUND`
- `SERVICE_NOT_FOUND`
- `CATEGORY_NOT_FOUND`

Use them where a not-found or permission error is raised. No Persian text
may appear outside `apps/common/messages.py`.

### 2. Permissions

Create `apps/businesses/permissions.py` and `apps/services/permissions.py`.

- Reuse `IsOwner`, `IsOwnerOrAdmin`, `IsAdmin` from `apps.accounts.permissions`
  where possible.
- `IsBusinessOwnerOrAdmin`: object-level permission; allow the request when
  the business's `owner` is the current user or the current user is staff.
  Implement `has_object_permission`.
- `IsServiceOwnerOrAdmin`: object-level permission; allow the request when
  the service's business `owner` is the current user or the current user is
  staff. Implement `has_object_permission`.
- Permission classes must handle anonymous users safely.

### 3. Business serializers (`apps/businesses/serializers.py`)

- `CategorySerializer` (ModelSerializer on `Category`):
  - Fields: `id`, `name`, `is_active`.
  - `id` read-only.
- `BusinessSerializer` (ModelSerializer on `Business`):
  - Fields: `id`, `owner`, `category`, `name`, `kind`, `description`,
    `address`, `phone`, `image`, `status`, `created_at`, `updated_at`.
  - `id`, `owner`, `status`, `created_at`, `updated_at` are read-only.
  - `category` is writable (nullable).
  - `image` is writable (ImageField).
  - `owner` is set from the request user in the view, never from input.
  - `status` is never writable from public input; it changes only through
    admin endpoints.

### 4. Service serializers (`apps/services/serializers.py`)

- `ServiceSerializer` (ModelSerializer on `Service`):
  - Fields: `id`, `business`, `name`, `description`, `duration_minutes`,
    `price`, `is_active`, `created_at`, `updated_at`.
  - `id`, `is_active`, `created_at`, `updated_at` are read-only.
  - `business` is writable on create and read-only on update.
  - `duration_minutes` and `price` are validated as positive / non-negative
    (model constraints already enforce this; serializer should reject
    invalid values with `400`).

### 5. Business views (`apps/businesses/views.py`, all class-based)

Use DRF viewsets or generics. Suggested routes (see section 7):

- `BusinessViewSet`:
  - `list`: public; returns only `approved` businesses. Supports
    `search` (on `name`, `description`), `category`, `kind`, `ordering`
    (`name`, `-created_at`), and `page`. Cached (see section 8).
  - `retrieve`: public for `approved` businesses; owner of that business and
    admin may retrieve any status.
  - `create`: owner or admin only; sets `owner` to the current user and
    `status` to `pending`. Returns `201`.
  - `update` / `partial_update`: owner of that business or admin only.
    Owner may not change `status` or `owner` (read-only fields). Admin may
    change any writable field.
  - `destroy`: owner of that business or admin only; sets `status` to
    `inactive` (no physical delete). Returns `204` or `200`.
  - `mine` action (`GET /businesses/mine/`): owner only; returns the
    current user's businesses in any status.
- `CategoryViewSet`:
  - `list`: public; returns only active categories.
  - `create`, `update`, `partial_update`, `destroy`: admin only.
- Admin business endpoints (separate views or a viewset):
  - `GET /admin/businesses/`: admin only; returns businesses in any status;
    supports search, filter and pagination.
  - `POST /admin/businesses/{id}/approve/`: admin only; sets status to
    `approved`.
  - `POST /admin/businesses/{id}/reject/`: admin only; sets status to
    `rejected`. Accepts an optional `reason` (ignored if no field).
  - `POST /admin/businesses/{id}/deactivate/`: admin only; sets status to
    `inactive`.

Object-level permission checks must return `403` (or `404` for hidden
resources) for non-owners.

### 6. Service views (`apps/services/views.py`, all class-based)

- `ServiceViewSet`:
  - `list`: public; returns only active services. Supports `business`
    filter and `page`. Supports `include_inactive=true` for the owner of that
    business or admin (then inactive services of that business are included).
    Cached when `business` is provided and `include_inactive` is not true
    (see section 8).
  - `retrieve`: public for active services; owner of the business and admin
    may retrieve inactive services too.
  - `create`: owner of the business given in the body or admin only. Validates
    that the business exists and that the current user owns it (or is admin).
    Returns `201`.
  - `update` / `partial_update`: owner of the business or admin only.
  - `destroy`: owner of the business or admin only; sets `is_active=False`
    (no physical delete). Returns `204` or `200`.

### 7. URLs

`apps/businesses/urls.py`:
- Register `BusinessViewSet` and `CategoryViewSet` with a DRF router.
- Add `businesses/mine/`.
- Add `admin/businesses/`, `admin/businesses/<int:pk>/approve/`,
  `admin/businesses/<int:pk>/reject/`, `admin/businesses/<int:pk>/deactivate/`.

`apps/services/urls.py`:
- Register `ServiceViewSet` with a DRF router.

`config/urls.py`:
- Include `apps.businesses.urls` and `apps.services.urls` under
  `/api/v1/` (alongside accounts).

### 8. Redis caching

Use `django.core.cache.cache`. Keys and TTLs:

- `businesses:list`: first page of the public approved business list with no
  search, no `category`, no `kind`, no `ordering`, and page 1. TTL 300
  seconds.
- `services:list:{business_id}`: active services of one business (default
  page, no `include_inactive`). TTL 300 seconds.

Rules:

- If the request has search, filters, non-default ordering or page other
  than 1, do not use the cache.
- Store the paginated response payload in the cache and return it on hit.
- Invalidate `businesses:list` after commit on any business create, update,
  deactivate, approve, reject or status change.
- Invalidate `services:list:{business_id}` after commit on any service
  create, update or deactivate for that business.
- Invalidation must run inside `transaction.on_commit` so stale data is not
  cached before the DB commit.
- Do not cache responses for authenticated owner/admin special views such as
  `mine` or `include_inactive`.

### 9. Object-level access and mass assignment

- `status` and `owner` of a business are never writable from public input.
- `is_active` of a service is never writable from public input.
- `business` of a service is writable only on create.
- Admin endpoints are the only way to change a business status.

### 10. Cleanup carried over

- Remove the stray `[TEMPLATE]` line from `.env.example` if it is still
  there.
- Normalize `.env.example` line endings to LF.

## Acceptance criteria

- `docker compose exec backend python manage.py check` exits 0.
- `migrate` exits 0.
- `makemigrations --check --dry-run` exits 0.
- `GET /api/v1/businesses/` returns only `approved` businesses.
- `GET /api/v1/businesses/{id}/` returns `404` for non-approved to public
  users; owner and admin can view their pending/rejected/inactive business.
- `POST /api/v1/businesses/` as owner creates a business with status
  `pending`; as customer returns `403`.
- Owner can edit and deactivate only their own business; other owner returns
  `403` (or `404`).
- `PATCH` with `status` or `owner` in the body does not change those fields.
- `GET /api/v1/categories/` returns only active categories.
- Category create/update/delete works for admin and returns `403` for others.
- `GET /api/v1/services/` returns only active services; `?business={id}`
  filters by business.
- Owner can create a service for their own business; creating for another
  owner's business returns `403` (or `404`).
- `include_inactive=true` works for the owner or admin of that business.
- Service delete deactivates (`is_active=False`), no physical delete.
- Admin can list all businesses, approve, reject and deactivate.
- `businesses:list` cache fills on first default request and clears after a
  business change.
- `services:list:{business_id}` cache fills on first filtered request and
  clears after a service change.
- All required tests pass.

## Required tests

Create `tests/test_businesses.py`. Use pytest-django and DRF's APIClient.
Share fixtures for users, categories, businesses and services. Tests must be
independent and repeatable.

1. **Public business list only approved**
   - Seed pending and approved businesses.
   - `GET /api/v1/businesses/` returns only approved ones.
2. **Business detail access**
   - Approved business is visible to public.
   - Pending business returns `404` to public and `200` to its owner and admin.
3. **Business create**
   - Owner creates business; status is `pending`.
   - Customer creating returns `403`.
4. **Business update and mass assignment**
   - Owner updates `name`; `status` and `owner` stay unchanged even if sent.
   - Other owner updating returns `403` (or `404`).
5. **Business deactivate**
   - Owner deletes own business; status becomes `inactive`; record still exists.
6. **Business mine**
   - Owner `GET /api/v1/businesses/mine/` returns own businesses in any status.
7. **Category access**
   - Public lists active categories.
   - Admin creates/updates/deletes category; customer/owner gets `403`.
8. **Admin business management**
   - Admin lists all businesses (any status).
   - Admin approve sets `approved`; reject sets `rejected`; deactivate sets
     `inactive`.
9. **Service create and ownership**
   - Owner creates service for own business; returns `201`.
   - Owner creating for another owner's business returns `403` (or `404`).
   - Customer creating returns `403`.
10. **Service list and filtering**
    - `GET /api/v1/services/?business={id}` returns active services.
    - Inactive services are hidden unless `include_inactive=true` by owner/admin.
11. **Service update and deactivate**
    - Owner updates own service; other owner gets `403` (or `404`).
    - Delete sets `is_active=False`.
12. **Business cache**
    - First default `GET /api/v1/businesses/` fills `businesses:list`.
    - After creating or changing a business, the cache key is cleared.
13. **Service cache**
    - First `GET /api/v1/services/?business={id}` fills
      `services:list:{id}`.
    - After creating or changing a service, the cache key is cleared.

## Constraints

- Stack: Python 3.12, Django 5.2, DRF, PostgreSQL 16, Redis 7, pytest.
- All views must be class-based (`APIView`, generics or `ViewSet`). No
  function-based views.
- All code, names, comments and tests in English. All user-facing text in
  Persian only in `apps/common/messages.py`.
- Do not add scheduling, availability, appointment, Celery or Swagger
  features in this phase.
- Do not edit `REQUIREMENTS.md` or `docs/` (except this prompt's
  verification output).
- Mass-assignment fields (`role`, `is_staff`, `is_superuser`, `owner`,
  `status`, `is_active` for services) must never be writable from public
  input.
- Use `transaction.on_commit` for cache invalidation.
- Image uploads follow Django's standard `ImageField` handling.

## Out of scope

- Scheduling, working hours, days off, blocked times (phase 05).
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
docker compose exec backend pytest tests/test_businesses.py
docker compose exec backend pytest
```

Confirm `.env.example` no longer has the `[TEMPLATE]` line and uses LF
line endings. Confirm no Persian text exists outside `apps/common/messages.py`.