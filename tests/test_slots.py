import datetime

import pytest

from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.businesses.models import Business, Category
from apps.common.jalali import TEHRAN, format_jalali_date, iranian_weekday, parse_jalali_date
from apps.scheduling.models import BlockedTime, DayOff, WorkingHour
from apps.services.models import Service
from apps.appointments.models import Appointment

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
def owner():
    return User.objects.create_user(
        email='owner@test.com', password='pass12345', full_name='Owner', role='owner'
    )


@pytest.fixture
def category():
    return Category.objects.create(name='Cat', is_active=True)


@pytest.fixture
def approved_business(owner, category):
    return Business.objects.create(
        owner=owner,
        category=category,
        name='Approved Biz',
        description='desc',
        address='addr',
        phone='123',
        status=Business.Status.APPROVED,
    )


@pytest.fixture
def service(approved_business):
    return Service.objects.create(
        business=approved_business,
        name='Slot Svc',
        description='d',
        duration_minutes=30,
        price=100,
        is_active=True,
    )


def setup_working_hours(business, weekday=0, start='09:00', end='12:00'):
    WorkingHour.objects.create(
        business=business,
        weekday=weekday,
        start_time=datetime.time.fromisoformat(start),
        end_time=datetime.time.fromisoformat(end),
    )


@pytest.mark.django_db
def test_slots_generated_from_working_hours(client, approved_business, service):
    future_date = '1406-01-01'
    gregorian = parse_jalali_date(future_date)
    wh_day = iranian_weekday(gregorian)
    setup_working_hours(approved_business, weekday=wh_day, start='09:00', end='10:30')
    resp = client.get(
        f'/api/v1/services/{service.pk}/slots/?date={future_date}'
    )
    assert resp.status_code == 200
    slots = resp.data['slots']
    assert len(slots) == 3


@pytest.mark.django_db
def test_dayoff_returns_empty(client, approved_business, service):
    future_date = '1406-01-02'
    gregorian = parse_jalali_date(future_date)
    wh_day = iranian_weekday(gregorian)
    setup_working_hours(approved_business, weekday=wh_day, start='09:00', end='12:00')
    DayOff.objects.create(business=approved_business, date=gregorian)
    resp = client.get(f'/api/v1/services/{service.pk}/slots/?date={future_date}')
    assert resp.status_code == 200
    assert resp.data['slots'] == []


@pytest.mark.django_db
def test_blocked_time_removes_slots(client, approved_business, service):
    future_date = '1406-01-03'
    gregorian = parse_jalali_date(future_date)
    wh_day = iranian_weekday(gregorian)
    setup_working_hours(approved_business, weekday=wh_day, start='09:00', end='12:00')
    bs = datetime.datetime.combine(gregorian, datetime.time(9, 30), tzinfo=TEHRAN)
    be = datetime.datetime.combine(gregorian, datetime.time(10, 0), tzinfo=TEHRAN)
    BlockedTime.objects.create(business=approved_business, start_time=bs, end_time=be)
    resp = client.get(f'/api/v1/services/{service.pk}/slots/?date={future_date}')
    assert resp.status_code == 200
    starts = [s['start_time_jalali'].split(' ')[1] for s in resp.data['slots']]
    assert '09:30' not in starts


@pytest.mark.django_db
def test_active_appointment_removes_slot(client, approved_business, service):
    future_date = '1406-01-04'
    gregorian = parse_jalali_date(future_date)
    wh_day = iranian_weekday(gregorian)
    setup_working_hours(approved_business, weekday=wh_day, start='09:00', end='12:00')
    from decimal import Decimal
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    end = start + datetime.timedelta(minutes=30)
    cust = User.objects.create_user(email='c@test.com', password='p', full_name='C')
    Appointment.objects.create(
        user=cust,
        business=approved_business,
        service=service,
        start_time=start,
        end_time=end,
        status=Appointment.Status.PENDING,
        price=Decimal('100'),
        duration_minutes=30,
        payment_deadline=start,
    )
    resp = client.get(f'/api/v1/services/{service.pk}/slots/?date={future_date}')
    assert resp.status_code == 200
    starts = [s['start_time_jalali'].split(' ')[1] for s in resp.data['slots']]
    assert '09:00' not in starts


@pytest.mark.django_db
def test_past_slots_removed(client, approved_business, service):
    resp = client.get(f'/api/v1/services/{service.pk}/slots/?date=1400-01-01')
    assert resp.status_code == 200
    assert resp.data['slots'] == []


@pytest.mark.django_db
def test_invalid_jalali_date(client, service):
    resp = client.get(f'/api/v1/services/{service.pk}/slots/?date=1405-13-40')
    assert resp.status_code == 400
    resp2 = client.get(f'/api/v1/services/{service.pk}/slots/')
    assert resp2.status_code == 400


@pytest.mark.django_db
def test_unknown_service_returns_404(client):
    resp = client.get('/api/v1/services/99999/slots/?date=1406-01-01')
    assert resp.status_code == 404


@pytest.mark.django_db
def test_inactive_service_returns_404(client, approved_business, service):
    service.is_active = False
    service.save()
    resp = client.get(f'/api/v1/services/{service.pk}/slots/?date=1406-01-01')
    assert resp.status_code == 404


@pytest.mark.django_db
def test_response_fields_and_offset(client, approved_business, service):
    future_date = '1406-01-05'
    gregorian = parse_jalali_date(future_date)
    wh_day = iranian_weekday(gregorian)
    setup_working_hours(approved_business, weekday=wh_day, start='09:00', end='09:30')
    resp = client.get(f'/api/v1/services/{service.pk}/slots/?date={future_date}')
    assert resp.status_code == 200
    assert resp.data['date'] == gregorian.isoformat()
    assert resp.data['date_jalali'] == future_date
    slot = resp.data['slots'][0]
    for field in ('start_time', 'end_time', 'start_time_jalali', 'end_time_jalali'):
        assert field in slot
    assert '+03:30' in slot['start_time']
    assert '+03:30' in slot['end_time']


@pytest.mark.django_db
def test_cache_key_set(client, approved_business, service):
    future_date = '1406-01-06'
    gregorian = parse_jalali_date(future_date)
    wh_day = iranian_weekday(gregorian)
    setup_working_hours(approved_business, weekday=wh_day, start='09:00', end='09:30')
    resp = client.get(f'/api/v1/services/{service.pk}/slots/?date={future_date}')
    assert resp.status_code == 200
    assert cache.get(f'slots:{service.pk}:{gregorian.isoformat()}') is not None


@pytest.mark.django_db
def test_tehran_weekday_used(client, approved_business, service):
    future_date = '1406-01-01'
    gregorian = parse_jalali_date(future_date)
    wh_day = iranian_weekday(gregorian)
    setup_working_hours(approved_business, weekday=wh_day, start='09:00', end='09:30')
    resp = client.get(f'/api/v1/services/{service.pk}/slots/?date={future_date}')
    assert resp.status_code == 200
    assert len(resp.data['slots']) == 1