from datetime import date, time, timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.appointments.models import Appointment
from apps.businesses.models import Business, Category
from apps.scheduling.models import BlockedTime, DayOff, WorkingHour
from apps.services.models import Service


def make_user(email="u@example.com", password="pass12345", full_name="User", role="customer"):
    return User.objects.create_user(email=email, password=password, full_name=full_name, role=role)


def make_business(owner, name="Biz"):
    return Business.objects.create(
        owner=owner,
        name=name,
        description="desc",
        address="addr",
        phone="123",
    )


def make_service(business, name="Svc", duration_minutes=30, price=Decimal("100")):
    return Service.objects.create(
        business=business,
        name=name,
        description="desc",
        duration_minutes=duration_minutes,
        price=price,
    )


@pytest.mark.django_db
def test_customer_registration_defaults():
    user = User.objects.create_user(email="c@example.com", password="pass12345", full_name="Customer One")
    reloaded = User.objects.get(pk=user.pk)
    assert reloaded.role == "customer"
    assert reloaded.is_staff is False
    assert reloaded.is_superuser is False
    assert reloaded.is_active is True
    assert reloaded.check_password("pass12345") is True


@pytest.mark.django_db
def test_superuser_creation():
    user = User.objects.create_superuser(email="a@example.com", password="pass12345", full_name="Admin One")
    reloaded = User.objects.get(pk=user.pk)
    assert reloaded.is_staff is True
    assert reloaded.is_superuser is True
    assert reloaded.role == "customer"


@pytest.mark.django_db
def test_duplicate_email():
    User.objects.create_user(email="dup@example.com", password="pass12345", full_name="First")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            User.objects.create_user(email="dup@example.com", password="pass12345", full_name="Second")


@pytest.mark.django_db
def test_business_defaults_and_owner_protection():
    owner = make_user(email="owner@example.com")
    business = Business.objects.create(
        owner=owner,
        name="Biz",
        description="desc",
        address="addr",
        phone="123",
    )
    assert business.status == "pending"
    assert business.kind == "clinic"
    with pytest.raises(ProtectedError):
        owner.delete()


@pytest.mark.django_db
def test_service_constraints():
    owner = make_user(email="owner2@example.com")
    business = make_business(owner)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Service.objects.create(
                business=business,
                name="S1",
                description="desc",
                duration_minutes=0,
                price=Decimal("10"),
            )
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Service.objects.create(
                business=business,
                name="S2",
                description="desc",
                duration_minutes=10,
                price=Decimal("-1"),
            )


@pytest.mark.django_db
def test_workinghour_constraints():
    owner = make_user(email="owner3@example.com")
    business = make_business(owner)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            WorkingHour.objects.create(
                business=business,
                weekday=1,
                start_time=time(10, 0),
                end_time=time(9, 0),
            )
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            WorkingHour.objects.create(
                business=business,
                weekday=7,
                start_time=time(9, 0),
                end_time=time(10, 0),
            )


@pytest.mark.django_db
def test_dayoff_uniqueness():
    owner = make_user(email="owner4@example.com")
    business = make_business(owner)
    DayOff.objects.create(business=business, date=date(2025, 1, 1))
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            DayOff.objects.create(business=business, date=date(2025, 1, 1))


@pytest.mark.django_db
def test_blockedtime_constraint():
    owner = make_user(email="owner5@example.com")
    business = make_business(owner)
    now = timezone.now()
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            BlockedTime.objects.create(
                business=business,
                start_time=now,
                end_time=now,
            )


@pytest.mark.django_db
def test_appointment_time_check_and_protect():
    owner = make_user(email="owner6@example.com")
    business = make_business(owner)
    service = make_service(business)
    user = make_user(email="cust6@example.com")
    now = timezone.now()
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Appointment.objects.create(
                user=user,
                business=business,
                service=service,
                start_time=now + timedelta(hours=1),
                end_time=now + timedelta(hours=1),
                price=Decimal("100"),
                duration_minutes=30,
                payment_deadline=now + timedelta(minutes=15),
            )
    appt = Appointment.objects.create(
        user=user,
        business=business,
        service=service,
        start_time=now + timedelta(hours=2),
        end_time=now + timedelta(hours=2, minutes=30),
        price=Decimal("100"),
        duration_minutes=30,
        payment_deadline=now + timedelta(minutes=15),
    )
    with pytest.raises(ProtectedError):
        service.delete()


@pytest.mark.django_db
def test_active_appointment_unique_constraint():
    owner = make_user(email="owner7@example.com")
    business = make_business(owner)
    service = make_service(business)
    user = make_user(email="cust7@example.com")
    now = timezone.now()
    start = now + timedelta(days=1)
    end = start + timedelta(minutes=30)
    appt1 = Appointment.objects.create(
        user=user,
        business=business,
        service=service,
        start_time=start,
        end_time=end,
        price=Decimal("100"),
        duration_minutes=30,
        payment_deadline=now + timedelta(minutes=15),
        status=Appointment.Status.PENDING,
    )
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Appointment.objects.create(
                user=user,
                business=business,
                service=service,
                start_time=start,
                end_time=end,
                price=Decimal("100"),
                duration_minutes=30,
                payment_deadline=now + timedelta(minutes=15),
                status=Appointment.Status.PENDING,
            )
    appt1.status = Appointment.Status.CANCELLED
    appt1.save()
    appt2 = Appointment.objects.create(
        user=user,
        business=business,
        service=service,
        start_time=start,
        end_time=end,
        price=Decimal("100"),
        duration_minutes=30,
        payment_deadline=now + timedelta(minutes=15),
        status=Appointment.Status.PENDING,
    )
    assert appt2.pk is not None
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Appointment.objects.create(
                user=user,
                business=business,
                service=service,
                start_time=start,
                end_time=end,
                price=Decimal("100"),
                duration_minutes=30,
                payment_deadline=now + timedelta(minutes=15),
                status=Appointment.Status.CONFIRMED,
            )


@pytest.mark.django_db
def test_admin_registration():
    from django.contrib import admin
    from django.apps import apps

    expected = {
        User,
        Category,
        Business,
        Service,
        WorkingHour,
        DayOff,
        BlockedTime,
        Appointment,
    }
    registered = set(admin.site._registry.keys())
    assert expected.issubset(registered)

    superuser = User.objects.create_superuser(
        email="admin@example.com", password="pass12345", full_name="Admin"
    )
    client = Client()
    client.force_login(superuser)
    response = client.get("/admin/accounts/user/add/")
    assert response.status_code == 200
