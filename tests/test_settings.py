from django.conf import settings


def test_time_zone_and_language():
    assert settings.TIME_ZONE == "Asia/Tehran"
    assert settings.USE_TZ is True
    assert settings.LANGUAGE_CODE == "fa"
    assert settings.CELERY_TIMEZONE == "Asia/Tehran"


def test_redis_db_separation():
    cache_location = settings.CACHES["default"]["LOCATION"]
    assert cache_location.endswith("/2")
    assert settings.CELERY_BROKER_URL.endswith("/1")


def test_app_configuration():
    assert "rest_framework" in settings.INSTALLED_APPS
    assert "rest_framework_simplejwt.token_blacklist" in settings.INSTALLED_APPS
    assert "django_filters" in settings.INSTALLED_APPS
    assert "django_celery_beat" in settings.INSTALLED_APPS
    assert "drf_spectacular" in settings.INSTALLED_APPS
