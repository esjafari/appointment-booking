# Phase 04 Report: Businesses, Categories and Services API with Caching

## Files created

- `apps/businesses/permissions.py`
- `apps/businesses/serializers.py`
- `apps/businesses/views.py`
- `apps/businesses/urls.py`
- `apps/services/permissions.py`
- `apps/services/serializers.py`
- `apps/services/views.py`
- `apps/services/urls.py`
- `tests/test_businesses.py`

## Files changed

- `apps/common/messages.py` (added `BUSINESS_NOT_FOUND`, `SERVICE_NOT_FOUND`, `CATEGORY_NOT_FOUND`)
- `apps/accounts/permissions.py` (wired `PERMISSION_DENIED` message into permission classes)
- `apps/accounts/serializers.py` (disabled automatic `UniqueValidator` on `email` so duplicate registration returns `EMAIL_ALREADY_EXISTS`)
- `config/urls.py` (included business and service routes under `/api/v1/`)
- `.env.example` (removed stray `[TEMPLATE]` line and normalized to LF)

## Commands run

- `docker compose exec backend python manage.py check` -> exit 0: `System check identified no issues (0 silenced).`
- `docker compose exec backend python manage.py migrate` -> exit 0: `No migrations to apply.`
- `docker compose exec backend python manage.py makemigrations --check --dry-run` -> exit 0: `No changes detected`
- `docker compose exec backend pytest tests/test_businesses.py` -> exit 0: `13 passed`
- `docker compose exec backend pytest` -> exit 0: `37 passed`
- Verified `.env.example` has no `[TEMPLATE]` line and uses LF line endings.
- Verified no Persian text exists outside `apps/common/messages.py`.

## Deviations

- Closed phase 03 review note: disabled the automatic `UniqueValidator` on `RegisterSerializer.email` and wired `PERMISSION_DENIED` into the account permission classes.
- `BusinessSerializer` keeps `status` and `owner` read-only; admin status changes go through dedicated approve/reject/deactivate endpoints.
- Service `business` field is read-only on update via serializer `__init__`.
- Cache invalidation runs inside `transaction.on_commit` as required.

## Open questions

- None.