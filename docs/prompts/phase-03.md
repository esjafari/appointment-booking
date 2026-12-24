# Phase 03: Authentication, JWT, Roles and Permissions

You are the Builder for a Django/DRF clinic appointment booking system.
Read `REQUIREMENTS.md` first. This prompt is self-contained; follow it
exactly. Phases 01 and 02 are done: the project runs in Docker Compose,
PostgreSQL holds all models, and the custom `User` model exists. Do not
build business, service, scheduling, appointment or cache features in this
phase.

## Goal
Add user registration, login, token refresh, logout, profile view/edit,
password change, role-based permission classes, request throttling for
auth endpoints, and the admin user-management API. Wire all auth routes
under `/api/v1/`. Add the Persian message constants module. Keep every
view class-based.

## Files likely affected
- `apps/common/__init__.py`, `apps/common/messages.py`
- `apps/accounts/serializers.py`, `views.py`, `urls.py`, `permissions.py`
- `config/settings.py` (throttle rates, JWT blacklist-related settings)
- `config/urls.py` (include account routes under `/api/v1/`)
- `tests/test_auth.py`
- `.env.example` (remove stray `[TEMPLATE]` line and normalize to LF if
  still present; carried over from the phase 02 review)

## Requirements to implement

### 1. Persian messages module
- Create `apps/common/__init__.py` and `apps/common/messages.py`.
- `messages.py` holds Persian user-facing strings as module-level constants.
  No other file may contain Persian text.
- Define at least these constants (names may vary, values must be Persian):
  `REGISTER_SUCCESS`, `EMAIL_ALREADY_EXISTS`, `INVALID_CREDENTIALS`,
  `LOGOUT_SUCCESS`, `INVALID_REFRESH_TOKEN`, `PROFILE_UPDATED`,
  `PASSWORD_CHANGED`, `INVALID_CURRENT_PASSWORD`, `PERMISSION_DENIED`,
  `USER_NOT_FOUND`, `ROLE_UPDATED`, `THROTTLED`, `VALIDATION_ERROR`.
- Use these constants in serializers and views instead of inline strings.

### 2. Permission classes (`apps/accounts/permissions.py`)
- Subclass `rest_framework.permissions.BasePermission`.
- `IsAdmin`: allow only users with `is_staff=True`.
- `IsOwner`: allow only users with `role == "owner"`.
- `IsCustomer`: allow only users with `role == "customer"`.
- `IsOwnerOrAdmin`: allow users with `role == "owner"` or `is_staff=True`.
- `IsAuthenticated` may be imported from DRF and reused.
- Permission checks must read attributes safely (handle anonymous users).
- Do not add object-level business permissions yet (later phases).

### 3. Serializers (`apps/accounts/serializers.py`)
- `RegisterSerializer` (ModelSerializer on `User`):
  - Fields: `email`, `full_name`, `phone`, `password` (write-only).
  - Validate `email` uniqueness; on duplicate raise a validation error with
    `EMAIL_ALREADY_EXISTS`.
  - `role`, `is_staff`, `is_superuser` are never accepted from input. Force
    `role="customer"`, `is_staff=False`, `is_superuser=False` on create.
  - Create the user with `User.objects.create_user(...)` and a hashed
    password.
  - Return basic user data (no tokens).
- `LoginSerializer`: subclass
  `rest_framework_simplejwt.serializers.TokenObtainPairSerializer`.
  - Override `validate` to raise a validation error with
    `INVALID_CREDENTIALS` when authentication fails.
- `ProfileSerializer` (ModelSerializer on `User`):
  - Read: `id`, `email`, `full_name`, `phone`, `role`.
  - `email` and `role` are read-only. `full_name` and `phone` are
    writable.
- `ChangePasswordSerializer`:
  - Fields: `current_password`, `new_password` (both write-only).
  - Validate `current_password` against the requesting user.
  - Validate `new_password` with Django password validators.
- `AdminUserListSerializer` (ModelSerializer on `User`):
  - Fields: `id`, `email`, `full_name`, `phone`, `role`, `is_staff`,
    `is_active`, `date_joined` (all read-only).
- `AdminUserRoleUpdateSerializer`:
  - Field `role` with choices `customer` / `owner`.
  - Update only `role`.

### 4. Views (`apps/accounts/views.py`, all class-based)
- `RegisterView`: `APIView`, permission `AllowAny`, throttle `AnonRateThrottle`.
  - POST: validate `RegisterSerializer`; on success create user and return
    `201` with the serialized user.
- `LoginView`: use `TokenObtainPairView` with `serializer_class=LoginSerializer`.
  Permission `AllowAny`, throttle `AnonRateThrottle`.
- `TokenRefreshView`: use SimpleJWT's default. Permission `AllowAny`.
- `LogoutView`: `APIView`, permission `IsAuthenticated`.
  - POST: accept `refresh` in the body. Blacklist it with
    `RefreshToken(refresh).blacklist()`. Return `200` with
    `LOGOUT_SUCCESS`. If the token is missing or invalid, return `400` with
    `INVALID_REFRESH_TOKEN`.
- `MeView`: `RetrieveUpdateAPIView` (or `APIView` with GET/PATCH), permission
  `IsAuthenticated`. GET returns `ProfileSerializer`. PATCH partial update
  returns `200` with updated data and `PROFILE_UPDATED` is not required in
  the body (the serialized object is enough).
- `ChangePasswordView`: `APIView`, permission `IsAuthenticated`.
  - POST: validate `ChangePasswordSerializer`; on success set the new
    password and return `200` with `PASSWORD_CHANGED`.
- `AdminUserListView`: `ListAPIView`, permission `IsAdmin`. Search by
  `email` and `full_name` (SearchFilter). Pagination applies.
- `AdminUserRoleUpdateView`: `UpdateAPIView` (PATCH), permission `IsAdmin`.
  Use `AdminUserRoleUpdateSerializer`. Return `200` with `ROLE_UPDATED`
  message plus the updated user.

### 5. URLs (`apps/accounts/urls.py`)
Define routes relative to `/api/v1/`:
- `auth/register/`
- `auth/login/`
- `auth/token/refresh/`
- `auth/logout/`
- `auth/me/`
- `auth/change-password/`
- `admin/users/`
- `admin/users/<int:pk>/role/`

### 6. URL wiring (`config/urls.py`)
- Import `include`.
- Set `api_v1_patterns` to include `apps.accounts.urls` (at the root of the
  v1 prefix) so the routes above resolve under `/api/v1/`.
- Keep `/admin/` for the Django admin panel.

### 7. Settings (`config/settings.py`)
- Add `DEFAULT_THROTTLE_RATES` to `REST_FRAMEWORK`: `anon` = `10/min`.
  (User rate is optional; set `user` = `1000/day` if needed.)
- Add `BLACKLIST_AFTER_ROTATION` handling: keep SimpleJWT defaults; no extra
  setting required unless the Builder wants rotation (not required).
- Ensure `rest_framework_simplejwt.token_blacklist` is installed (already
  is) and its migrations are applied.

### 8. Cleanup carried from the phase 02 review
- Remove the stray `[TEMPLATE]` line from `.env.example` if it is still
  there.
- Normalize `.env.example` line endings to LF.

## Acceptance criteria
- `docker compose exec backend python manage.py check` exits 0.
- `migrate` exits 0 (blacklist tables present).
- `makemigrations --check --dry-run` exits 0.
- Register creates a `customer` user; duplicate email returns `400`.
- Sending `role` or `is_staff` in the register payload does not change the
  created user.
- Login returns `access` and `refresh`; refresh works; logout blacklists the
  refresh token.
- Requests without or with an invalid token return `401`.
- Password change works with the correct current password and fails with
  `400` otherwise.
- Profile PATCH updates `full_name` and `phone` only; `email` and `role` stay
  unchanged.
- Admin can list users and change a user's role; non-admin gets `403`.
- Throttling returns `429` after the configured limit.
- All required tests pass.

## Required tests
Create `tests/test_auth.py`. Use pytest-django and the Django test client
or DRF's APIClient. Share a superuser fixture or helper. Tests must be
independent and repeatable.

1. **Register success**
   - Input: POST `/api/v1/auth/register/` with `email`, `full_name`,
     `password`.
   - Action: request.
   - Expected result: status `201`; user exists with `role="customer"`,
     `is_staff is False`.
   - Expected status code: `201`.
2. **Duplicate email**
   - Input: two registrations with the same email.
   - Action: second request.
   - Expected result: status `400`.
   - Expected status code: `400`.
3. **Register ignores role and is_staff**
   - Input: POST with `role="owner"` and `is_staff=True` in the payload.
   - Action: request.
   - Expected result: status `201`; created user has `role="customer"`,
     `is_staff is False`.
   - Expected status code: `201`.
4. **Login success**
   - Input: a registered user's email and password.
   - Action: POST `/api/v1/auth/login/`.
   - Expected result: status `200`; response contains `access` and
     `refresh`.
   - Expected status code: `200`.
5. **Token refresh**
   - Input: a valid refresh token.
   - Action: POST `/api/v1/auth/token/refresh/`.
   - Expected result: status `200`; response contains `access`.
   - Expected status code: `200`.
6. **Logout blacklists refresh**
   - Input: a logged-in user's refresh token.
   - Action: POST `/api/v1/auth/logout/`, then POST refresh with the same
     token.
   - Expected result: logout `200`; refresh attempt `401`.
   - Expected status code: `200` (logout), `401` (refresh).
7. **No or invalid token**
   - Input: request to `/api/v1/auth/me/` without a token, then with a
     bogus token.
   - Action: GET.
   - Expected result: status `401` in both cases.
   - Expected status code: `401`.
8. **Change password**
   - Input: correct current password and a new password; then wrong current
     password.
   - Action: POST `/api/v1/auth/change-password/`.
   - Expected result: first `200`; second `400`.
   - Expected status code: `200`, then `400`.
9. **Profile update**
   - Input: PATCH `/api/v1/auth/me/` with `full_name` and `phone`, plus
     `email` and `role` in the payload.
   - Action: request.
   - Expected result: status `200`; `full_name` and `phone` updated;
     `email` and `role` unchanged.
   - Expected status code: `200`.
10. **Admin user list and role change**
    - Input: a superuser and a normal user.
    - Action: GET `/api/v1/admin/users/` as superuser; PATCH
      `/api/v1/admin/users/{id}/role/` with `role="owner"`.
    - Expected result: list `200`; role change `200`; user's role becomes
      `owner`. The same requests as a normal user return `403`.
    - Expected status code: `200` / `403`.

## Constraints
- Stack: Python 3.12, Django 5.2, DRF, PostgreSQL 16, Redis 7, pytest.
- All views must be class-based (`APIView`, generics or `ViewSet`). No
  function-based views.
- All code, names, comments and tests in English. All user-facing text
  (API messages, emails, site text) in Persian; Persian text only in
  `apps/common/messages.py` (and email templates if used).
- Do not add business, service, scheduling, appointment, cache or Celery
  features in this phase.
- Do not edit `REQUIREMENTS.md` or `docs/` (except this prompt's
  verification output).
- Throttling uses DRF's `AnonRateThrottle` with the rate from settings.
- Passwords must be hashed via Django's `set_password`.
- Mass-assignment fields (`role`, `is_staff`, `is_superuser`, `owner`,
  `status`) must never be writable from public input.

## Out of scope
- Business, category, service, scheduling, appointment APIs (later phases).
- `apps/common/jalali.py` (phase 05).
- Redis caching and locking (phases 04 and 07).
- Celery tasks and emails (phase 08).
- Swagger / OpenAPI documentation (phase 09).
- Admin business/appointment/stats endpoints (phases 04 and 09).

## Verification commands
```bash
docker compose exec backend python manage.py check
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend pytest tests/test_auth.py
docker compose exec backend pytest
```
Confirm `.env.example` no longer has the `[TEMPLATE]` line and uses LF
line endings. Confirm no Persian text exists outside `apps/common/messages.py`.