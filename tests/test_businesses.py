import pytest
from django.core.cache import cache
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.businesses.models import Business, Category
from apps.services.models import Service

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


@pytest.fixture
def pending_business(owner, category):
    return Business.objects.create(
        owner=owner,
        category=category,
        name="Pending Biz",
        description="desc",
        address="addr",
        phone="123",
        status=Business.Status.PENDING,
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
def test_public_business_list_only_approved(client, approved_business, pending_business):
    resp = client.get("/api/v1/businesses/")
    assert resp.status_code == 200
    names = [b["name"] for b in resp.data["results"]]
    assert "Approved Biz" in names
    assert "Pending Biz" not in names


@pytest.mark.django_db
def test_business_detail_access(
    client, owner, superuser, approved_business, pending_business
):
    resp = client.get(f"/api/v1/businesses/{approved_business.pk}/")
    assert resp.status_code == 200

    resp = client.get(f"/api/v1/businesses/{pending_business.pk}/")
    assert resp.status_code == 404

    login(client, "owner@test.com")
    resp = client.get(f"/api/v1/businesses/{pending_business.pk}/")
    assert resp.status_code == 200

    client.credentials()
    login(client, "admin@test.com")
    resp = client.get(f"/api/v1/businesses/{pending_business.pk}/")
    assert resp.status_code == 200


@pytest.mark.django_db
def test_business_create(client, owner, customer):
    login(client, "owner@test.com")
    resp = client.post(
        "/api/v1/businesses/",
        {
            "name": "New Biz",
            "description": "d",
            "address": "a",
            "phone": "1",
            "kind": "clinic",
        },
        format="json",
    )
    assert resp.status_code == 201
    assert resp.data["status"] == "pending"

    client.credentials()
    login(client, "cust@test.com")
    resp = client.post(
        "/api/v1/businesses/",
        {"name": "Cust Biz", "description": "d", "address": "a", "phone": "1"},
        format="json",
    )
    assert resp.status_code == 403


@pytest.mark.django_db
def test_business_update_and_mass_assignment(
    client, owner, other_owner, approved_business
):
    login(client, "owner@test.com")
    resp = client.patch(
        f"/api/v1/businesses/{approved_business.pk}/",
        {"name": "Renamed", "status": "approved", "owner": 999},
        format="json",
    )
    assert resp.status_code == 200
    assert resp.data["name"] == "Renamed"
    approved_business.refresh_from_db()
    assert approved_business.name == "Renamed"
    assert approved_business.status == Business.Status.APPROVED
    assert approved_business.owner.email == "owner@test.com"

    client.credentials()
    login(client, "owner2@test.com")
    resp = client.patch(
        f"/api/v1/businesses/{approved_business.pk}/",
        {"name": "Hacked"},
        format="json",
    )
    assert resp.status_code in (403, 404)


@pytest.mark.django_db
def test_business_deactivate(client, owner, approved_business):
    login(client, "owner@test.com")
    resp = client.delete(f"/api/v1/businesses/{approved_business.pk}/")
    assert resp.status_code in (200, 204)
    approved_business.refresh_from_db()
    assert approved_business.status == Business.Status.INACTIVE


@pytest.mark.django_db
def test_business_mine(client, owner, approved_business, pending_business):
    login(client, "owner@test.com")
    resp = client.get("/api/v1/businesses/mine/")
    assert resp.status_code == 200
    data = resp.data
    if isinstance(data, dict) and "results" in data:
        items = data["results"]
    else:
        items = data
    names = [b["name"] for b in items]
    assert "Approved Biz" in names
    assert "Pending Biz" in names


@pytest.mark.django_db
def test_category_access(client, superuser, customer, owner):
    resp = client.get("/api/v1/categories/")
    assert resp.status_code == 200

    login(client, "admin@test.com")
    resp = client.post(
        "/api/v1/categories/", {"name": "NewCat", "is_active": True}, format="json"
    )
    assert resp.status_code == 201
    cat_id = resp.data["id"]

    resp = client.patch(
        f"/api/v1/categories/{cat_id}/", {"name": "RenamedCat"}, format="json"
    )
    assert resp.status_code == 200

    resp = client.delete(f"/api/v1/categories/{cat_id}/")
    assert resp.status_code in (200, 204)

    client.credentials()
    login(client, "cust@test.com")
    resp = client.post(
        "/api/v1/categories/", {"name": "X", "is_active": True}, format="json"
    )
    assert resp.status_code == 403

    client.credentials()
    login(client, "owner@test.com")
    resp = client.post(
        "/api/v1/categories/", {"name": "Y", "is_active": True}, format="json"
    )
    assert resp.status_code == 403


@pytest.mark.django_db
def test_admin_business_management(
    client, superuser, owner, approved_business, pending_business
):
    login(client, "admin@test.com")

    resp = client.get("/api/v1/admin/businesses/")
    assert resp.status_code == 200
    data = resp.data
    items = data["results"] if isinstance(data, dict) and "results" in data else data
    assert len(items) >= 2

    # approve
    resp = client.post(f"/api/v1/admin/businesses/{pending_business.pk}/approve/")
    assert resp.status_code == 200
    pending_business.refresh_from_db()
    assert pending_business.status == Business.Status.APPROVED

    # reject (use a new pending)
    rejected_biz = Business.objects.create(
        owner=owner,
        name="ToReject",
        description="d",
        address="a",
        phone="1",
        status=Business.Status.PENDING,
    )
    resp = client.post(f"/api/v1/admin/businesses/{rejected_biz.pk}/reject/")
    assert resp.status_code == 200
    rejected_biz.refresh_from_db()
    assert rejected_biz.status == Business.Status.REJECTED

    # deactivate
    resp = client.post(f"/api/v1/admin/businesses/{approved_business.pk}/deactivate/")
    assert resp.status_code == 200
    approved_business.refresh_from_db()
    assert approved_business.status == Business.Status.INACTIVE


@pytest.mark.django_db
def test_service_create_and_ownership(
    client, owner, other_owner, customer, approved_business
):
    other_business = Business.objects.create(
        owner=other_owner,
        name="Other Biz",
        description="d",
        address="a",
        phone="1",
        status=Business.Status.APPROVED,
    )

    login(client, "owner@test.com")
    resp = client.post(
        "/api/v1/services/",
        {
            "business": approved_business.pk,
            "name": "Svc",
            "description": "d",
            "duration_minutes": 30,
            "price": 100,
        },
        format="json",
    )
    assert resp.status_code == 201

    resp = client.post(
        "/api/v1/services/",
        {
            "business": other_business.pk,
            "name": "Svc2",
            "description": "d",
            "duration_minutes": 30,
            "price": 100,
        },
        format="json",
    )
    assert resp.status_code in (403, 404)

    client.credentials()
    login(client, "cust@test.com")
    resp = client.post(
        "/api/v1/services/",
        {
            "business": approved_business.pk,
            "name": "Svc3",
            "description": "d",
            "duration_minutes": 30,
            "price": 100,
        },
        format="json",
    )
    assert resp.status_code == 403


@pytest.mark.django_db
def test_service_list_and_filtering(
    client, owner, approved_business
):
    active_svc = Service.objects.create(
        business=approved_business,
        name="Active Svc",
        description="d",
        duration_minutes=30,
        price=100,
        is_active=True,
    )
    inactive_svc = Service.objects.create(
        business=approved_business,
        name="Inactive Svc",
        description="d",
        duration_minutes=30,
        price=100,
        is_active=False,
    )

    resp = client.get(f"/api/v1/services/?business={approved_business.pk}")
    assert resp.status_code == 200
    data = resp.data
    items = data["results"] if isinstance(data, dict) and "results" in data else data
    names = [s["name"] for s in items]
    assert "Active Svc" in names
    assert "Inactive Svc" not in names

    login(client, "owner@test.com")
    resp = client.get(
        f"/api/v1/services/?business={approved_business.pk}&include_inactive=true"
    )
    assert resp.status_code == 200
    data = resp.data
    items = data["results"] if isinstance(data, dict) and "results" in data else data
    names = [s["name"] for s in items]
    assert "Inactive Svc" in names


@pytest.mark.django_db
def test_service_update_and_deactivate(
    client, owner, other_owner, approved_business
):
    svc = Service.objects.create(
        business=approved_business,
        name="Svc",
        description="d",
        duration_minutes=30,
        price=100,
        is_active=True,
    )
    other_business = Business.objects.create(
        owner=other_owner,
        name="Other Biz",
        description="d",
        address="a",
        phone="1",
        status=Business.Status.APPROVED,
    )
    other_svc = Service.objects.create(
        business=other_business,
        name="Other Svc",
        description="d",
        duration_minutes=30,
        price=100,
        is_active=True,
    )

    login(client, "owner@test.com")
    resp = client.patch(
        f"/api/v1/services/{svc.pk}/",
        {"name": "Renamed Svc"},
        format="json",
    )
    assert resp.status_code == 200
    svc.refresh_from_db()
    assert svc.name == "Renamed Svc"

    # mass assignment: is_active and business read-only on update
    resp = client.patch(
        f"/api/v1/services/{svc.pk}/",
        {"is_active": False, "business": other_business.pk},
        format="json",
    )
    assert resp.status_code == 200
    svc.refresh_from_db()
    assert svc.is_active is True
    assert svc.business == approved_business

    resp = client.patch(
        f"/api/v1/services/{other_svc.pk}/",
        {"name": "Hacked"},
        format="json",
    )
    assert resp.status_code in (403, 404)

    resp = client.delete(f"/api/v1/services/{svc.pk}/")
    assert resp.status_code in (200, 204)
    svc.refresh_from_db()
    assert svc.is_active is False


@pytest.mark.django_db(transaction=True)
def test_business_cache(client, owner, category):
    resp = client.get("/api/v1/businesses/")
    assert resp.status_code == 200
    assert cache.get("businesses:list") is not None

    login(client, "owner@test.com")
    resp = client.post(
        "/api/v1/businesses/",
        {"name": "Cache Biz", "description": "d", "address": "a", "phone": "1"},
        format="json",
    )
    assert resp.status_code == 201
    assert cache.get("businesses:list") is None


@pytest.mark.django_db(transaction=True)
def test_service_cache(client, owner, approved_business):
    login(client, "owner@test.com")
    resp = client.post(
        "/api/v1/services/",
        {
            "business": approved_business.pk,
            "name": "Cache Svc",
            "description": "d",
            "duration_minutes": 30,
            "price": 100,
        },
        format="json",
    )
    assert resp.status_code == 201
    cache.clear()

    resp = client.get(f"/api/v1/services/?business={approved_business.pk}")
    assert resp.status_code == 200
    assert cache.get(f"services:list:{approved_business.pk}") is not None

    resp = client.post(
        "/api/v1/services/",
        {
            "business": approved_business.pk,
            "name": "Cache Svc 2",
            "description": "d",
            "duration_minutes": 30,
            "price": 100,
        },
        format="json",
    )
    assert resp.status_code == 201
    assert cache.get(f"services:list:{approved_business.pk}") is None