import datetime

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.appointments.models import Appointment
from apps.businesses.models import Business, Category
from apps.common.jalali import TEHRAN, parse_jalali_date, format_jalali_date
from apps.scheduling.models import WorkingHour
from apps.services.models import Service

User = get_user_model()


@pytest.fixture
def admin_user():
    return User.objects.create_superuser(
        email="admin@test.com", password="pass12345", full_name="Admin"
    )


@pytest.fixture
def owner():
    return User.objects.create_user(
        email="owner@test.com", password="pass12345", full_name="Owner", role="owner"
    )


@pytest.fixture
def customer():
    return User.objects.create_user(
        email="cust@test.com", password="pass12345", full_name="Customer"
    )


@pytest.fixture
def other_customer():
    return User.objects.create_user(
        email="cust2@test.com", password="pass12345", full_name="Customer2"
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
def service(approved_business):
    return Service.objects.create(
        business=approved_business,
        name="Appt Svc",
        description="d",
        duration_minutes=30,
        price=100,
        is_active=True,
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
def test_admin_appointments_list_and_permission(
    admin_user, customer, other_customer, approved_business, service
):
    now = timezone.now()
    a1 = Appointment.objects.create(
        user=customer,
        business=approved_business,
        service=service,
        start_time=now + datetime.timedelta(days=1),
        end_time=now + datetime.timedelta(days=1, minutes=30),
        status=Appointment.Status.PENDING,
        price=service.price,
        duration_minutes=service.duration_minutes,
        payment_deadline=now + datetime.timedelta(minutes=15),
    )
    a2 = Appointment.objects.create(
        user=other_customer,
        business=approved_business,
        service=service,
        start_time=now + datetime.timedelta(days=2),
        end_time=now + datetime.timedelta(days=2, minutes=30),
        status=Appointment.Status.CONFIRMED,
        price=service.price,
        duration_minutes=service.duration_minutes,
        payment_deadline=now + datetime.timedelta(minutes=15),
    )

    client = APIClient()
    login(client, "admin@test.com")
    resp = client.get("/api/v1/admin/appointments/")
    assert resp.status_code == 200
    assert set(resp.data.keys()) >= {"count", "next", "previous", "results"}
    ids = [item["id"] for item in resp.data["results"]]
    assert ids == [a2.id, a1.id]
    assert resp.data["count"] == 2

    # non-admin forbidden
    c2 = APIClient()
    login(c2, "cust@test.com")
    resp2 = c2.get("/api/v1/admin/appointments/")
    assert resp2.status_code == 403


@pytest.mark.django_db
def test_admin_appointments_filters(
    admin_user, customer, approved_business, service
):
    now = timezone.now()
    a1 = Appointment.objects.create(
        user=customer,
        business=approved_business,
        service=service,
        start_time=now + datetime.timedelta(days=1),
        end_time=now + datetime.timedelta(days=1, minutes=30),
        status=Appointment.Status.PENDING,
        price=service.price,
        duration_minutes=service.duration_minutes,
        payment_deadline=now + datetime.timedelta(minutes=15),
    )
    a2 = Appointment.objects.create(
        user=customer,
        business=approved_business,
        service=service,
        start_time=now + datetime.timedelta(days=2),
        end_time=now + datetime.timedelta(days=2, minutes=30),
        status=Appointment.Status.CANCELLED,
        price=service.price,
        duration_minutes=service.duration_minutes,
        payment_deadline=now + datetime.timedelta(minutes=15),
    )

    client = APIClient()
    login(client, "admin@test.com")

    resp = client.get("/api/v1/admin/appointments/?status=PENDING")
    assert resp.status_code == 200
    assert [x["id"] for x in resp.data["results"]] == [a1.id]

    resp = client.get(f"/api/v1/admin/appointments/?service={service.pk}")
    assert resp.status_code == 200
    assert {x["id"] for x in resp.data["results"]} == {a1.id, a2.id}

    day = (now + datetime.timedelta(days=1)).astimezone(TEHRAN).date()
    jalali = format_jalali_date(day)
    resp = client.get(f"/api/v1/admin/appointments/?date={jalali}")
    assert resp.status_code == 200
    assert [x["id"] for x in resp.data["results"]] == [a1.id]


@pytest.mark.django_db
def test_admin_stats_counts(admin_user, customer, other_customer, approved_business, service):
    now = timezone.now()
    today = now.astimezone(TEHRAN).date()
    # create a few appointments with different statuses (both today)
    Appointment.objects.create(
        user=customer,
        business=approved_business,
        service=service,
        start_time=datetime.datetime.combine(today, datetime.time(12, 0), tzinfo=TEHRAN),
        end_time=datetime.datetime.combine(today, datetime.time(12, 30), tzinfo=TEHRAN),
        status=Appointment.Status.PENDING,
        price=service.price,
        duration_minutes=service.duration_minutes,
        payment_deadline=now + datetime.timedelta(minutes=15),
    )
    Appointment.objects.create(
        user=other_customer,
        business=approved_business,
        service=service,
        start_time=datetime.datetime.combine(today, datetime.time(12, 30), tzinfo=TEHRAN),
        end_time=datetime.datetime.combine(today, datetime.time(13, 0), tzinfo=TEHRAN),
        status=Appointment.Status.CONFIRMED,
        price=service.price,
        duration_minutes=service.duration_minutes,
        payment_deadline=now + datetime.timedelta(minutes=15),
    )

    client = APIClient()
    login(client, "admin@test.com")
    resp = client.get("/api/v1/admin/stats/")
    assert resp.status_code == 200
    data = resp.data
    assert data["users_count"] == 4
    assert data["businesses_by_status"]["approved"] == 1
    assert data["businesses_by_status"]["pending"] == 0
    assert data["appointments_by_status"]["PENDING"] == 1
    assert data["appointments_by_status"]["CONFIRMED"] == 1
    assert data["appointments_by_status"]["REJECTED"] == 0
    assert data["appointments_by_status"]["CANCELLED"] == 0
    assert data["appointments_by_status"]["COMPLETED"] == 0
    assert data["appointments_by_status"]["NO_SHOW"] == 0
    # appointments today: the two have future start times maybe not today? They are today (now + hours)
    assert data["appointments_today"] == 2

    # non-admin forbidden
    c2 = APIClient()
    login(c2, "cust@test.com")
    resp2 = c2.get("/api/v1/admin/stats/")
    assert resp2.status_code == 403