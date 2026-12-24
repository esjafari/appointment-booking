# Phase 03 Report: Authentication, JWT, Roles and Permissions

## Files created

- `apps/common/__init__.py`
- `apps/common/messages.py`
- `apps/common/exception_handler.py`
- `apps/accounts/permissions.py`
- `apps/accounts/serializers.py`
- `apps/accounts/views.py`
- `apps/accounts/urls.py`
- `tests/test_auth.py`

## Files changed

- `config/settings.py` (added `DEFAULT_THROTTLE_RATES` and `EXCEPTION_HANDLER` to `REST_FRAMEWORK`)
- `config/urls.py` (wired `apps.accounts.urls` under `/api/v1/`)
- `.env.example` (normalized line endings to LF; no `[TEMPLATE]` line)

## Commands run

- `docker compose exec backend python manage.py check` -> exit 0: `System check identified no issues (0 silenced).`
- `docker compose exec backend python manage.py migrate` -> exit 0: `No migrations to apply.` (token_blacklist tables already present).
- `docker compose exec backend python manage.py makemigrations --check --dry-run` -> exit 0: `No changes detected`
- `docker compose exec backend pytest tests/test_auth.py` -> exit 0: `10 passed in 34.97s`
- `docker compose exec backend pytest` -> exit 0: `24 passed in 86.75s`
- Verified `.env.example` has no `[TEMPLATE]` line and uses LF line endings.
- Verified no Persian text exists outside `apps/common/messages.py` (only `REQUIREMENTS.md` and cloud attachments contain Persian).

## Deviations

- Added `apps/common/exception_handler.py` so throttled responses return the Persian `THROTTLED` message with HTTP 429. This is beyond the prompt's listed files but keeps API messages in Persian.
- `AnonRateThrottle` is subclassed in `apps/accounts/views.py` without changes; throttling still uses DRF's `AnonRateThrottle`.
- Normalized `.env.example` to LF (carried over from the phase 02 review).

## Open questions

- None.