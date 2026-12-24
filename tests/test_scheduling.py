import pytest

from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.businesses.models import Business, Category
from apps.services.models import Service
from apps.scheduling.models import BlockedTime, DayOff, WorkingHour

User = get_user_model()


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def superuser():
    return User.objects.create_superuser(
        email="admin@test.com", password="pass12345", full_name="Admin"
    )


@pytest.fixture
def owner():
    return User.objects.create_user(
        email="owner@test.com", password="pass12345", full_name="Owner", role="owner"
    )


@pytest.fixture
def other_owner():
    return User.objects.create_user(
        email="owner2@test.com", password="pass12345", full_name="Owner2", role="owner"
    )


@pytest.fixture
def customer():
    return User.objects.create_user(
        email="cust@test.com", password="pass12345", full_name="Customer"
    )


@pytest.fixture
def category():
    return Category.objects.create(name="Cat", is_active=True)


@pytest.fixture
def approved_business(owner, category):
    return Business.objects.create(
        owner=owner,
        category=category,
        name="Approved Biz",
        description="desc",
        address="addr",
        phone="123",
        status=Business.Status.APPROVED,
    )


def login(client, email, password="pass12345"):
    resp = client.post(
        "/api/v1/auth/login/",
        {"email": email, "password": password},
        format="json",
    )
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.data['access']}")
    return resp


@pytest.mark.django_db
def test_working_hours_put_get_replace(client, owner, approved_business):
    login(client, "owner@test.com")
    payload = {
        "working_hours": [
            {"weekday": 0, "start_time": "09:00", "end_time": "12:00"},
            {"weekday": 0, "start_time": "13:00", "end_time": "17:00"},
        ]
    }
    resp = client.put(
        f"/api/v1/businesses/{approved_business.pk}/working-hours/",
        payload,
        format="json",
    )
    assert resp.status_code == 200
    assert len(resp.data["working_hours"]) == 2

    resp = client.get(
        f"/api/v1/businesses/{approved_business.pk}/working-hours/"
    )
    assert resp.status_code == 200
    assert len(resp.data["working_hours"]) == 2

    # replace
    payload2 = {
        "working_hours": [
            {"weekday": 1, "start_time": "10:00", "end_time": "11:00"}
        ]
    }
    resp = client.put(
        f"/api/v1/businesses/{approved_business.pk}/working-hours/",
        payload2,
        format="json",
    )
    assert resp.status_code == 200
    resp = client.get(
        f"/api/v1/businesses/{approved_business.pk}/working-hours/"
    )
    assert len(resp.data["working_hours"]) == 1
    assert resp.data["working_hours"][0]["weekday"] == 1


@pytest.mark.django_db
def test_working_hours_overlap(client, owner, approved_business):
    login(client, "owner@test.com")
    payload = {
        "working_hours": [
            {"weekday": 0, "start_time": "09:00", "end_time": "12:00"},
            {"weekday": 0, "start_time": "11:00", "end_time": "13:00"},
        ]
    }
    resp = client.put(
        f"/api/v1/businesses/{approved_business.pk}/working-hours/",
        payload,
        format="json",
    )
    assert resp.status_code == 400


@pytest.mark.django_db
def test_working_hours_invalid_range(client, owner, approved_business):
    login(client, "owner@test.com")
    payload = {
        "working_hours": [
            {"weekday": 0, "start_time": "12:00", "end_time": "09:00"}
        ]
    }
    resp = client.put(
        f"/api/v1/businesses/{approved_business.pk}/working-hours/",
        payload,
        format="json",
    )
    assert resp.status_code == 400


@pytest.mark.django_db
def test_working_hours_object_level(client, owner, other_owner, customer, approved_business):
    # public GET
    resp = client.get(f"/api/v1/businesses/{approved_business.pk}/working-hours/")
    assert resp.status_code == 200

    # other owner
    login(client, "owner2@test.com")
    resp = client.put(
        f"/api/v1/businesses/{approved_business.pk}/working-hours/",
        {"working_hours": []},
        format="json",
    )
    assert resp.status_code in (403, 404)

    # customer
    client.credentials()
    login(client, "cust@test.com")
    resp = client.put(
        f"/api/v1/businesses/{approved_business.pk}/working-hours/",
        {"working_hours": []},
        format="json",
    )
    assert resp.status_code == 403


@pytest.mark.django_db
def test_dayoff_create_get_duplicate_delete_invalid(client, owner, approved_business):
    login(client, "owner@test.com")
    resp = client.post(
        f"/api/v1/businesses/{approved_business.pk}/days-off/",
        {"date": "1405-10-01", "reason": "holiday"},
        format="json",
    )
    assert resp.status_code == 201
    assert "date_jalali" in resp.data
    dayoff_id = resp.data["id"]

    resp = client.get(f"/api/v1/businesses/{approved_business.pk}/days-off/")
    assert resp.status_code == 200
    items = resp.data["results"] if isinstance(resp.data, dict) and "results" in resp.data else resp.data
    assert any(d["id"] == dayoff_id for d in items)

    # duplicate
    resp = client.post(
        f"/api/v1/businesses/{approved_business.pk}/days-off/",
        {"date": "1405-10-01"},
        format="json",
    )
    assert resp.status_code == 400

    # invalid
    resp = client.post(
        f"/api/v1/businesses/{approved_business.pk}/days-off/",
        {"date": "1405-13-40"},
        format="json",
    )
    assert resp.status_code == 400

    # delete
    resp = client.delete(f"/api/v1/days-off/{dayoff_id}/")
    assert resp.status_code == 204

    # not found
    resp = client.delete(f"/api/v1/days-off/{dayoff_id}/")
    assert resp.status_code == 404


@pytest.mark.django_db
def test_blocked_time_create_delete_invalid(client, owner, approved_business):
    login(client, "owner@test.com")
    resp = client.post(
        f"/api/v1/businesses/{approved_business.pk}/blocked-times/",
        {
            "start_time": "2026-03-21T12:00:00+03:30",
            "end_time": "2026-03-21T13:00:00+03:30",
            "reason": "lunch",
        },
        format="json",
    )
    assert resp.status_code == 201
    bt_id = resp.data["id"]

    # invalid range
    resp = client.post(
        f"/api/v1/businesses/{approved_business.pk}/blocked-times/",
        {
            "start_time": "2026-03-21T13:00:00+03:30",
            "end_time": "2026-03-21T12:00:00+03:30",
        },
        format="json",
    )
    assert resp.status_code == 400

    resp = client.delete(f"/api/v1/blocked-times/{bt_id}/")
    assert resp.status_code == 204

    resp = client.delete(f"/api/v1/blocked-times/{bt_id}/")
    assert resp.status_code == 404


@pytest.mark.django_db(transaction=True)
def test_cache_invalidation(client, owner, approved_business):
    service = Service.objects.create(
        business=approved_business,
        name="Cache Svc",
        description="d",
        duration_minutes=30,
        price=100,
        is_active=True,
    )
    cache.set(f"slots:{service.pk}:1", "x")
    login(client, "owner@test.com")
    payload = {"working_hours": []}
    resp = client.put(
        f"/api/v1/businesses/{approved_business.pk}/working-hours/",
        payload,
        format="json",
    )
    assert resp.status_code == 200
    assert cache.get(f"slots:{service.pk}:1") is None