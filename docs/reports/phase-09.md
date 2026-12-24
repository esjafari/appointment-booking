# Phase 09 Report: OpenAPI / Swagger documentation and admin stats

## Files changed

- `config/settings.py`: added `drf_spectacular` to `INSTALLED_APPS`, `DEFAULT_SCHEMA_CLASS`, and `SPECTACULAR_SETTINGS`.
- `config/urls.py`: added `/api/schema/`, `/api/docs/`, `/api/redoc/` routes.
- `apps/common/messages.py`: added Swagger title/description and area summary constants and booking example labels.
- `apps/accounts/views.py`: added `@extend_schema` to all endpoints; added `serializer_class` attributes.
- `apps/businesses/views.py`: added `@extend_schema_view` and action decorators.
- `apps/services/views.py`: added `@extend_schema_view`.
- `apps/scheduling/views.py`: added `@extend_schema` to all endpoints; added `serializer_class` attributes.
- `apps/appointments/views.py`: added `@extend_schema` to all endpoints and two new admin views; added `serializer_class` attributes; renamed slot path parameter to `id`.
- `apps/appointments/serializers.py`: added `AdminStatsSerializer`; added type hints to SerializerMethodField getters.
- `apps/appointments/urls.py`: added `admin/appointments/` and `admin/stats/` routes; changed slot path converter to `<int:id>`.
- `apps/scheduling/serializers.py`: added type hint to `get_date_jalali`.
- `apps/appointments/locks.py`: narrowed/logged the Lua fallback in `release_lock`.
- `apps/appointments/migrations/0002_beat_schedule.py`: repaired an existing periodic task row.
- `tests/test_schema.py`: new.
- `tests/test_admin.py`: new.
- `tests/test_settings.py`: assert `drf_spectacular` in `INSTALLED_APPS`.

## Commands and results

- `manage.py check`: exit 0.
- `manage.py migrate`: exit 0, no migrations to apply.
- `manage.py makemigrations --check --dry-run`: exit 0, no changes detected.
- Fresh DB migration: exit 0; periodic task row present and enabled.
- `manage.py spectacular --file /tmp/schema.yaml`: exit 0, 0 errors, 0 warnings.
- `manage.py generateschema --generator_class drf_spectacular.generators.SchemaGenerator`: exit 0.
- `pytest tests/test_schema.py tests/test_admin.py`: 8 passed.
- `pytest --create-db`: 103 passed, 91 warnings.

## Tests and output

- `tests/test_schema.py`: 5 tests passed.
- `tests/test_admin.py`: 3 tests passed.
- Full suite: 103 passed in 345.57s.

## Deviations

- `manage.py generateschema` without `--generator_class` is incompatible with drf-spectacular's `AutoSchema`; used `spectacular` (and `generateschema` with the drf-spectacular generator class) instead. Both produced 0 warnings/errors.
- The slot path parameter was renamed from `service_pk` to `id` so the generated path matches `/api/v1/services/{id}/slots/`. URL resolution is unchanged.

## Open questions

- None blocking. The schema endpoint returns YAML by default (drf-spectacular default); JSON is available via `?format=json` or the JSON renderer.