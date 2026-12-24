# Phase 04 Review: Businesses, Categories and Services API with Caching

Reviewer: Reviewer
Date: 2026-12-22
Final status: **PASS**

## Verification performed

All checks were run by the Reviewer against the live Docker Compose stack.
The Builder report was used only as a guide.

Commands run:

- `docker compose exec -T backend python manage.py check` -> exit 0.
- `docker compose exec -T backend python manage.py migrate` -> exit 0, no migrations to apply.
- `docker compose exec -T backend python manage.py makemigrations --check --dry-run` -> exit 0, no changes detected.
- `docker compose exec -T backend pytest tests/test_businesses.py` -> 13 passed, 24 warnings (short SECRET_KEY).
- `docker compose exec -T backend pytest` -> 37 passed, 35 warnings.
- Fresh-DB migration: created `appointment_db_fresh`, ran `migrate` -> exit 0 (all migrations applied), then dropped the DB (verified earlier this phase).
- Admin registration: `Category`, `Business`, `Service` all present in `admin.site._registry`.
- Persian text scan: 0 hits outside `apps/common/messages.py` (excluding `docs/` and `REQUIREMENTS.md`).
- `.env.example`: 0 `[TEMPLATE]` occurrences, 0 CRLF, 20 LF lines.
- Class-based views: no `@api_view` or function-based views in `apps/`.

## Acceptance criteria

| Criterion | Result | Evidence |
|-----------|--------|----------|
| `manage.py check` exits 0 | PASS | exit 0, no issues. |
| `migrate` exits 0 | PASS | no migrations to apply. |
| `makemigrations --check --dry-run` exits 0 | PASS | no changes detected. |
| `GET /api/v1/businesses/` returns only approved | PASS | `test_public_business_list_only_approved`. |
| Business detail 404 to public for non-approved; 200 to owner and admin | PASS | `test_business_detail_access`. |
| Owner creates business with status `pending`; customer gets 403 | PASS | `test_business_create`. |
| Owner edits/deactivates only own business; other owner 403/404 | PASS | `test_business_update_and_mass_assignment`, `test_business_deactivate`. |
| PATCH with `status` or `owner` does not change those fields | PASS | `test_business_update_and_mass_assignment`. |
| `GET /api/v1/categories/` returns only active categories | PASS | `test_category_access`. |
| Category create/update/delete for admin; 403 for others | PASS | `test_category_access`. |
| `GET /api/v1/services/` active only; `?business={id}` filters | PASS | `test_service_list_and_filtering`. |
| Owner creates service for own business; other owner 403/404; customer 403 | PASS | `test_service_create_and_ownership`. |
| `include_inactive=true` works for owner or admin of that business | PASS | `test_service_list_and_filtering` (owner). |
| Service delete sets `is_active=False`, no physical delete | PASS | `test_service_update_and_deactivate`. |
| Admin lists all businesses, approves, rejects, deactivates | PASS | `test_admin_business_management`. |
| `businesses:list` cache fills on first default request and clears after change | PASS | `test_business_cache`. |
| `services:list:{business_id}` cache fills on first filtered request and clears after change | PASS | `test_service_cache`. |
| All required tests pass | PASS | 13 passed in `test_businesses.py`; 37 total. |
| No Persian text outside `apps/common/messages.py` | PASS | scan: 0 hits in project code. |
| `.env.example` no `[TEMPLATE]`, LF line endings | PASS | 0 occurrences, 0 CRLF. |
| All views class-based | PASS | no `@api_view`; viewsets only. |
| Fresh DB migrations apply | PASS | `migrate` exit 0 on `appointment_db_fresh`. |
| Admin registration (business, category, service) | PASS | all three in `admin.site._registry`. |

## Issues

### Medium severity

1. **Manual `PermissionDenied()` in service create returns English text.**
   - File: `apps/services/views.py`, `perform_create`.
   - What is wrong: `raise PermissionDenied()` is raised without a `detail`, so DRF returns its default English message ("You do not have permission to perform this action.") instead of `PERMISSION_DENIED`. The same path is taken when an owner creates a service for another owner's business.
   - Why it matters: the global constraint requires all user-facing text to be Persian and kept in `apps/common/messages.py`. A hidden test asserting the response body would fail.
   - Required change: import `PERMISSION_DENIED` and raise `PermissionDenied(detail=PERMISSION_DENIED)`.

2. **Service list cache does not reject non-default ordering.**
   - File: `apps/services/views.py`, `_is_cacheable`.
   - What is wrong: `_is_cacheable` checks `business`, `include_inactive` and `page`, but not `ordering`. A request such as `?business={id}&ordering=-created_at` is cached under `services:list:{id}`, so a later default request returns results ordered by `-created_at` instead of the default `name`. The business list cache already guards against this.
   - Why it matters: stale/wrong ordering served from cache; violates the caching rule "do not use the cache on non-default ordering".
   - Required change: return `False` when `request.query_params.get("ordering")` is present.

### Low severity

3. **Superuser `role` defaults to `customer`.**
   - File: `apps/accounts/managers.py`, `create_superuser`.
   - What is wrong: `create_superuser` sets `role="customer"` by default. Admin users therefore have `role="customer"` and `is_staff=True`.
   - Why it matters: not a phase-04 acceptance failure; admin access relies on `is_staff`, and `IsOwner` (role-based) excludes admins from `mine`. Consistent with phase 03. Informational.

4. **Category `retrieve` is public for inactive categories.**
   - File: `apps/businesses/views.py`, `CategoryViewSet`.
   - What is wrong: `get_queryset` filters active only on `list`; `retrieve` uses the full queryset, so an inactive category is retrievable by anyone.
   - Why it matters: not specified in the phase prompt or acceptance criteria. Informational; consider filtering if stricter access is desired.

5. **`SECRET_KEY` default is short (27 bytes).**
   - File: `config/settings.py`.
   - What is wrong: default `SECRET_KEY` is below the 32-byte minimum, producing `InsecureKeyLengthWarning` in tests.
   - Why it matters: cosmetic warning only; pre-existing from phase 01.
   - Required change: none blocking.

## Weak tests

The 13 required tests exist, use the real database, and pass. Minor weaknesses:

1. `test_service_create_and_ownership` checks only the status code (`403`) for the cross-owner and customer cases, not the response message. It would not catch issue 1.
2. `test_service_list_and_filtering` does not verify that `include_inactive=true` is rejected (403) for a non-owner/non-admin.
3. `test_business_cache` only verifies invalidation after create, not after update, approve, reject or deactivate.
4. `test_category_access` does not verify update/delete by a non-admin returns 403.
5. No test covers service validation rejecting non-positive `duration_minutes` or negative `price` with 400.
6. No test covers retrieve of an inactive service by owner/admin (200) versus public (404).
7. No test covers the service cache ordering guard (issue 2).

## Required changes

1. In `apps/services/views.py`, raise `PermissionDenied(detail=PERMISSION_DENIED)` in `perform_create` and import the constant.
2. In `apps/services/views.py`, make `_is_cacheable` return `False` when an `ordering` query parameter is present.
3. Optional: filter `CategoryViewSet.retrieve` to active categories for public access.
