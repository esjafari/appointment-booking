import datetime
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import fakeredis
import pytest
import redis
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.test import APIClient

from apps.appointments.locks import (
    _lock_key,
    acquire_lock,
    appointment_lock,
    release_lock,
)
from apps.appointments.models import Appointment
from apps.businesses.models import Business, Category
from apps.common.jalali import (
    TEHRAN,
    format_jalali_date,
    iranian_weekday,
    parse_jalali_date,
    to_tehran_date,
)
from apps.common.messages import (
    APPOINTMENT_NOT_FOUND,
    APPOINTMENT_NOT_PENDING,
    APPOINTMENT_SLOT_NOT_AVAILABLE,
    APPOINTMENT_START_IN_PAST,
    CANNOT_CANCEL_APPOINTMENT,
    INVALID_APPOINTMENT_TRANSITION,
    INVALID_JALALI_DATE,
    PAYMENT_DEADLINE_EXPIRED,
    PERMISSION_DENIED,
    SERVICE_NOT_FOUND,
    SLOT_BEING_BOOKED,
)
from apps.scheduling.models import WorkingHour
from apps.services.models import Service

User = get_user_model()


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def stub_email_tasks():
    with mock.patch(
        "apps.appointments.tasks.send_booking_confirmation_email.delay"
    ), mock.patch(
        "apps.appointments.tasks.send_appointment_reminder.apply_async"
    ), mock.patch("apps.appointments.tasks.send_status_change_email.delay"):
        yield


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


def setup_working_hours(business, weekday, start="09:00", end="12:00"):
    WorkingHour.objects.create(
        business=business,
        weekday=weekday,
        start_time=datetime.time.fromisoformat(start),
        end_time=datetime.time.fromisoformat(end),
    )


def future_date_with_wh(approved_business):
    future_date = "1406-01-10"
    gregorian = parse_jalali_date(future_date)
    wh_day = iranian_weekday(gregorian)
    setup_working_hours(approved_business, weekday=wh_day, start="09:00", end="12:00")
    return future_date, gregorian


def create_appointment(
    service,
    user,
    start_time,
    status=Appointment.Status.PENDING,
    payment_deadline=None,
    cancel_reason="",
):
    return Appointment.objects.create(
        user=user,
        business=service.business,
        service=service,
        start_time=start_time,
        end_time=start_time + datetime.timedelta(minutes=service.duration_minutes),
        status=status,
        price=service.price,
        duration_minutes=service.duration_minutes,
        payment_deadline=payment_deadline
        or timezone.now() + datetime.timedelta(minutes=15),
        cancel_reason=cancel_reason,
    )


def lock_redis_client():
    return redis.from_url(settings.REDIS_LOCK_URL)


def get_ids(api_client, url="/api/v1/appointments/"):
    resp = api_client.get(url)
    assert resp.status_code == 200
    assert set(resp.data.keys()) == {"count", "next", "previous", "results"}
    return {item["id"] for item in resp.data["results"]}


@pytest.mark.django_db
def test_booking_valid_slot(client, customer, approved_business, service):
    future_date, gregorian = future_date_with_wh(approved_business)
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    start_iso = start.isoformat()
    lock_key = _lock_key(service.pk, start.astimezone(datetime.timezone.utc))
    lock_redis_client().delete(lock_key)

    login(client, "cust@test.com")
    resp = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start_iso, "note": "hi"},
        format="json",
    )
    assert resp.status_code == 201
    assert resp.data["status"] == "PENDING"
    created = parse_datetime(resp.data["created_at"])
    deadline = parse_datetime(resp.data["payment_deadline"])
    assert created is not None
    assert deadline is not None
    delta = deadline - created
    assert abs(delta - datetime.timedelta(minutes=15)) < datetime.timedelta(seconds=5)
    assert lock_redis_client().get(lock_key) is None


@pytest.mark.django_db
def test_booking_same_slot_twice(client, customer, other_customer, approved_business, service):
    future_date, gregorian = future_date_with_wh(approved_business)
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    start_iso = start.isoformat()
    lock_key = _lock_key(service.pk, start.astimezone(datetime.timezone.utc))
    lock_redis_client().delete(lock_key)

    login(client, "cust@test.com")
    resp1 = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start_iso},
        format="json",
    )
    assert resp1.status_code == 201
    assert lock_redis_client().get(lock_key) is None

    # second user
    client.credentials()
    login(client, "cust2@test.com")
    resp2 = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start_iso},
        format="json",
    )
    assert resp2.status_code == 409
    assert resp2.data["detail"] == SLOT_BEING_BOOKED
    assert lock_redis_client().get(lock_key) is None


@pytest.mark.django_db(transaction=True)
def test_concurrency_one_appointment(client, customer, other_customer, approved_business, service):
    future_date, gregorian = future_date_with_wh(approved_business)
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    start_iso = start.isoformat()

    statuses = []
    errors = []

    def book(email):
        try:
            c = APIClient()
            r = c.post(
                "/api/v1/auth/login/",
                {"email": email, "password": "pass12345"},
                format="json",
            )
            c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
            resp = c.post(
                "/api/v1/appointments/",
                {"service": service.pk, "start_time": start_iso},
                format="json",
            )
            statuses.append(resp.status_code)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=2) as ex:
        futures = [ex.submit(book, "cust@test.com"), ex.submit(book, "cust2@test.com")]
        for future in futures:
            future.result()

    assert errors == []
    assert sorted(statuses) == [201, 409]
    count = Appointment.objects.filter(service=service, start_time=start).count()
    assert count == 1


@pytest.mark.django_db
def test_lock_released():
    server = fakeredis.FakeServer()
    fake = fakeredis.FakeRedis(server=server)
    start = datetime.datetime(2026, 1, 1, 0, 0, tzinfo=datetime.timezone.utc)

    client, key, token = acquire_lock(1, start, redis_client=fake)
    assert client is not None
    assert fake.get(key) is not None
    # wrong token must not release the lock
    release_lock(client, key, "wrong-token")
    assert fake.get(key) is not None
    release_lock(client, key, token)
    assert fake.get(key) is None

    # failed acquire returns None
    fake.set("lock:appointment:2:2026-01-01T00:00:00+00:00", "x")
    c, k, t = acquire_lock(2, start, redis_client=fake)
    assert c is None


@pytest.mark.django_db
def test_pay_and_deadline(client, customer, approved_business, service):
    future_date, gregorian = future_date_with_wh(approved_business)
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    start_iso = start.isoformat()
    login(client, "cust@test.com")
    resp = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start_iso},
        format="json",
    )
    appt_id = resp.data["id"]
    # pay
    resp = client.post(f"/api/v1/appointments/{appt_id}/pay/", {}, format="json")
    assert resp.status_code == 200
    assert resp.data["status"] == "CONFIRMED"

    # pay again -> not pending
    resp = client.post(f"/api/v1/appointments/{appt_id}/pay/", {}, format="json")
    assert resp.status_code == 400
    assert resp.data["detail"] == APPOINTMENT_NOT_PENDING

    # deadline expired scenario: create new appointment and manipulate deadline
    resp = client.post(
        "/api/v1/appointments/",
        {
            "service": service.pk,
            "start_time": datetime.datetime.combine(
                gregorian, datetime.time(9, 30), tzinfo=TEHRAN
            ).isoformat(),
        },
        format="json",
    )
    appt_id2 = resp.data["id"]
    a = Appointment.objects.get(pk=appt_id2)
    a.payment_deadline = timezone.now() - datetime.timedelta(minutes=1)
    a.save(update_fields=["payment_deadline"])
    resp = client.post(f"/api/v1/appointments/{appt_id2}/pay/", {}, format="json")
    assert resp.status_code == 400
    assert resp.data["detail"] == PAYMENT_DEADLINE_EXPIRED


@pytest.mark.django_db
def test_cancel_rules(client, customer, approved_business, service):
    future_date, gregorian = future_date_with_wh(approved_business)
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    start_iso = start.isoformat()
    login(client, "cust@test.com")
    resp = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start_iso},
        format="json",
    )
    appt_id = resp.data["id"]
    # cancel before start
    resp = client.post(
        f"/api/v1/appointments/{appt_id}/cancel/",
        {"cancel_reason": "busy"},
        format="json",
    )
    assert resp.status_code == 200
    assert resp.data["status"] == "CANCELLED"

    # cancel after start time -> 400
    resp2 = client.post(
        "/api/v1/appointments/",
        {
            "service": service.pk,
            "start_time": datetime.datetime.combine(
                gregorian, datetime.time(9, 30), tzinfo=TEHRAN
            ).isoformat(),
        },
        format="json",
    )
    appt_id2 = resp2.data["id"]
    a = Appointment.objects.get(pk=appt_id2)
    a.start_time = timezone.now() - datetime.timedelta(hours=1)
    a.end_time = a.start_time + datetime.timedelta(minutes=30)
    a.save(update_fields=["start_time", "end_time"])
    resp = client.post(f"/api/v1/appointments/{appt_id2}/cancel/", {}, format="json")
    assert resp.status_code == 400
    assert resp.data["detail"] == CANNOT_CANCEL_APPOINTMENT


@pytest.mark.django_db
def test_transitions(client, owner, customer, approved_business, service, superuser):
    future_date, gregorian = future_date_with_wh(approved_business)
    c = APIClient()
    login(c, "cust@test.com")
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    resp = c.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start.isoformat()},
        format="json",
    )
    appt_id = resp.data["id"]

    # owner confirms
    login(client, "owner@test.com")
    resp = client.post(f"/api/v1/appointments/{appt_id}/confirm/", {}, format="json")
    assert resp.status_code == 200
    assert resp.data["status"] == "CONFIRMED"

    # confirm again -> 400
    resp = client.post(f"/api/v1/appointments/{appt_id}/confirm/", {}, format="json")
    assert resp.status_code == 400

    # reject a confirmed appointment -> 400
    resp = client.post(
        f"/api/v1/appointments/{appt_id}/reject/", {"reason": "no"}, format="json"
    )
    assert resp.status_code == 400

    # complete and no-show on a future confirmed appointment -> 400
    resp = client.post(f"/api/v1/appointments/{appt_id}/complete/", {}, format="json")
    assert resp.status_code == 400
    assert resp.data["detail"] == INVALID_APPOINTMENT_TRANSITION
    resp = client.post(f"/api/v1/appointments/{appt_id}/no-show/", {}, format="json")
    assert resp.status_code == 400
    assert resp.data["detail"] == INVALID_APPOINTMENT_TRANSITION

    # complete a confirmed appointment whose start time is in the past
    past_start = timezone.now() - datetime.timedelta(hours=2)
    past_complete = create_appointment(
        service, customer, past_start, status=Appointment.Status.CONFIRMED
    )
    resp = client.post(
        f"/api/v1/appointments/{past_complete.pk}/complete/", {}, format="json"
    )
    assert resp.status_code == 200
    assert resp.data["status"] == "COMPLETED"

    # complete again -> 400
    resp = client.post(
        f"/api/v1/appointments/{past_complete.pk}/complete/", {}, format="json"
    )
    assert resp.status_code == 400

    # no-show on a confirmed appointment whose start time is in the past
    past_start2 = timezone.now() - datetime.timedelta(hours=3)
    past_no_show = create_appointment(
        service, customer, past_start2, status=Appointment.Status.CONFIRMED
    )
    resp = client.post(
        f"/api/v1/appointments/{past_no_show.pk}/no-show/", {}, format="json"
    )
    assert resp.status_code == 200
    assert resp.data["status"] == "NO_SHOW"

    # reject on a pending appointment
    c2 = APIClient()
    login(c2, "cust@test.com")
    start2 = datetime.datetime.combine(gregorian, datetime.time(9, 30), tzinfo=TEHRAN)
    resp = c2.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start2.isoformat()},
        format="json",
    )
    appt_id2 = resp.data["id"]
    login(client, "owner@test.com")
    resp = client.post(
        f"/api/v1/appointments/{appt_id2}/reject/", {"reason": "no"}, format="json"
    )
    assert resp.status_code == 200
    assert resp.data["status"] == "REJECTED"

    # cancel a rejected appointment -> 400
    resp = client.post(f"/api/v1/appointments/{appt_id2}/cancel/", {}, format="json")
    assert resp.status_code == 400
    assert resp.data["detail"] == INVALID_APPOINTMENT_TRANSITION


@pytest.mark.django_db
def test_list_filters_and_permissions(
    client,
    customer,
    other_customer,
    owner,
    other_owner,
    superuser,
    approved_business,
    service,
):
    future_date, gregorian = future_date_with_wh(approved_business)
    start1 = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    start2 = datetime.datetime.combine(gregorian, datetime.time(9, 30), tzinfo=TEHRAN)

    c = APIClient()
    login(c, "cust@test.com")
    r = c.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start1.isoformat()},
        format="json",
    )
    appt1 = r.data["id"]

    c2 = APIClient()
    login(c2, "cust2@test.com")
    r = c2.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start2.isoformat()},
        format="json",
    )
    appt2 = r.data["id"]

    # owner cancels the second appointment so the status filter has two groups
    login(client, "owner@test.com")
    resp = client.post(f"/api/v1/appointments/{appt2}/cancel/", {}, format="json")
    assert resp.status_code == 200

    # customer sees only own
    assert get_ids(c) == {appt1}
    # other customer sees only own
    assert get_ids(c2) == {appt2}
    # owner sees business appointments
    login(client, "owner@test.com")
    assert get_ids(client) == {appt1, appt2}
    # admin sees all appointments
    admin = APIClient()
    login(admin, "admin@test.com")
    assert get_ids(admin) == {appt1, appt2}
    # another owner sees no appointments of this business
    other = APIClient()
    login(other, "owner2@test.com")
    assert get_ids(other) == set()

    # exact filters
    assert get_ids(admin, "/api/v1/appointments/?status=PENDING") == {appt1}
    assert get_ids(admin, "/api/v1/appointments/?status=CANCELLED") == {appt2}
    assert get_ids(admin, f"/api/v1/appointments/?service={service.pk}") == {
        appt1,
        appt2,
    }
    jalali = format_jalali_date(gregorian)
    assert get_ids(admin, f"/api/v1/appointments/?date={jalali}") == {appt1, appt2}

    resp = admin.get("/api/v1/appointments/?date=1405-13-40")
    assert resp.status_code == 400
    assert resp.data["detail"] == INVALID_JALALI_DATE


@pytest.mark.django_db
def test_detail_permission(
    client, customer, other_customer, approved_business, service, superuser
):
    future_date, gregorian = future_date_with_wh(approved_business)
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    c = APIClient()
    login(c, "cust@test.com")
    r = c.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start.isoformat()},
        format="json",
    )
    appt_id = r.data["id"]

    # other customer -> 403
    c2 = APIClient()
    login(c2, "cust2@test.com")
    resp = c2.get(f"/api/v1/appointments/{appt_id}/")
    assert resp.status_code == 403

    # owner -> 200
    login(client, "owner@test.com")
    resp = client.get(f"/api/v1/appointments/{appt_id}/")
    assert resp.status_code == 200

    # admin -> 200
    admin = APIClient()
    login(admin, "admin@test.com")
    resp = admin.get(f"/api/v1/appointments/{appt_id}/")
    assert resp.status_code == 200

    # missing appointment -> 404
    resp = admin.get("/api/v1/appointments/999999/")
    assert resp.status_code == 404
    assert resp.data["detail"] == APPOINTMENT_NOT_FOUND


@pytest.mark.django_db
def test_action_permission_denials(
    client,
    customer,
    other_customer,
    owner,
    other_owner,
    superuser,
    approved_business,
    service,
):
    start = timezone.now() + datetime.timedelta(days=2)
    appointment = create_appointment(service, customer, start)

    # pay by another customer -> 403
    c2 = APIClient()
    login(c2, "cust2@test.com")
    resp = c2.post(f"/api/v1/appointments/{appointment.pk}/pay/", {}, format="json")
    assert resp.status_code == 403
    assert resp.data["detail"] == PERMISSION_DENIED

    # pay by business owner -> 403
    o = APIClient()
    login(o, "owner@test.com")
    resp = o.post(f"/api/v1/appointments/{appointment.pk}/pay/", {}, format="json")
    assert resp.status_code == 403
    assert resp.data["detail"] == PERMISSION_DENIED

    # management actions by the customer -> 403
    cust = APIClient()
    login(cust, "cust@test.com")
    for action in ("confirm", "reject", "complete", "no-show"):
        resp = cust.post(
            f"/api/v1/appointments/{appointment.pk}/{action}/", {}, format="json"
        )
        assert resp.status_code == 403
        assert resp.data["detail"] == PERMISSION_DENIED

    # management actions by another owner -> 403
    other = APIClient()
    login(other, "owner2@test.com")
    for action in ("confirm", "reject", "complete", "no-show", "cancel"):
        resp = other.post(
            f"/api/v1/appointments/{appointment.pk}/{action}/", {}, format="json"
        )
        assert resp.status_code == 403
        assert resp.data["detail"] == PERMISSION_DENIED

    # cancel by another customer -> 403
    resp = c2.post(f"/api/v1/appointments/{appointment.pk}/cancel/", {}, format="json")
    assert resp.status_code == 403
    assert resp.data["detail"] == PERMISSION_DENIED

    # admin performs an owner action
    admin = APIClient()
    login(admin, "admin@test.com")
    resp = admin.post(
        f"/api/v1/appointments/{appointment.pk}/confirm/", {}, format="json"
    )
    assert resp.status_code == 200
    assert resp.data["status"] == "CONFIRMED"


@pytest.mark.django_db(transaction=True)
def test_slot_cache_invalidated(client, customer, approved_business, service):
    future_date, gregorian = future_date_with_wh(approved_business)
    # prime cache
    resp = client.get(f"/api/v1/services/{service.pk}/slots/?date={future_date}")
    assert cache.get(f"slots:{service.pk}:{gregorian.isoformat()}") is not None

    login(client, "cust@test.com")
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    resp = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start.isoformat()},
        format="json",
    )
    assert resp.status_code == 201
    assert cache.get(f"slots:{service.pk}:{gregorian.isoformat()}") is None


@pytest.mark.django_db(transaction=True)
def test_slot_cache_invalidated_on_status_actions(
    client, customer, approved_business, service
):
    base_future = timezone.now() + datetime.timedelta(days=3)

    def cache_key_for(appointment):
        return "slots:{}:{}".format(
            service.pk, to_tehran_date(appointment.start_time).isoformat()
        )

    cust = APIClient()
    login(cust, "cust@test.com")

    # pay
    appt = create_appointment(service, customer, base_future)
    key = cache_key_for(appt)
    cache.set(key, {"slots": []}, 60)
    resp = cust.post(f"/api/v1/appointments/{appt.pk}/pay/", {}, format="json")
    assert resp.status_code == 200
    assert cache.get(key) is None

    # confirm
    appt = create_appointment(
        service, customer, base_future + datetime.timedelta(hours=2)
    )
    key = cache_key_for(appt)
    cache.set(key, {"slots": []}, 60)
    login(client, "owner@test.com")
    resp = client.post(f"/api/v1/appointments/{appt.pk}/confirm/", {}, format="json")
    assert resp.status_code == 200
    assert cache.get(key) is None

    # reject
    appt = create_appointment(
        service, customer, base_future + datetime.timedelta(hours=4)
    )
    key = cache_key_for(appt)
    cache.set(key, {"slots": []}, 60)
    resp = client.post(
        f"/api/v1/appointments/{appt.pk}/reject/", {"reason": "no"}, format="json"
    )
    assert resp.status_code == 200
    assert cache.get(key) is None

    # cancel by customer
    appt = create_appointment(
        service, customer, base_future + datetime.timedelta(hours=6)
    )
    key = cache_key_for(appt)
    cache.set(key, {"slots": []}, 60)
    resp = cust.post(
        f"/api/v1/appointments/{appt.pk}/cancel/", {"cancel_reason": "busy"}, format="json"
    )
    assert resp.status_code == 200
    assert cache.get(key) is None

    # complete a past confirmed appointment
    past = timezone.now() - datetime.timedelta(hours=1)
    appt = create_appointment(
        service, customer, past, status=Appointment.Status.CONFIRMED
    )
    key = cache_key_for(appt)
    cache.set(key, {"slots": []}, 60)
    login(client, "owner@test.com")
    resp = client.post(f"/api/v1/appointments/{appt.pk}/complete/", {}, format="json")
    assert resp.status_code == 200
    assert cache.get(key) is None

    # no-show on a past confirmed appointment
    past2 = timezone.now() - datetime.timedelta(hours=2)
    appt = create_appointment(
        service, customer, past2, status=Appointment.Status.CONFIRMED
    )
    key = cache_key_for(appt)
    cache.set(key, {"slots": []}, 60)
    resp = client.post(f"/api/v1/appointments/{appt.pk}/no-show/", {}, format="json")
    assert resp.status_code == 200
    assert cache.get(key) is None


@pytest.mark.django_db
def test_booking_non_bookable_or_past(client, customer, approved_business, service):
    future_date, gregorian = future_date_with_wh(approved_business)
    # non-bookable: 13:00 outside working hours 09-12
    start = datetime.datetime.combine(gregorian, datetime.time(13, 0), tzinfo=TEHRAN)
    login(client, "cust@test.com")
    resp = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start.isoformat()},
        format="json",
    )
    assert resp.status_code == 400
    assert resp.data["detail"] == APPOINTMENT_SLOT_NOT_AVAILABLE

    # past
    past_start = datetime.datetime(2020, 1, 1, 9, 0, tzinfo=TEHRAN)
    resp = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": past_start.isoformat()},
        format="json",
    )
    assert resp.status_code == 400
    assert resp.data["detail"] == APPOINTMENT_START_IN_PAST


@pytest.mark.django_db
def test_booking_unknown_inactive_service(
    client, customer, approved_business, service, other_owner, category
):
    future_date, gregorian = future_date_with_wh(approved_business)
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    login(client, "cust@test.com")
    # unknown service
    resp = client.post(
        "/api/v1/appointments/",
        {"service": 99999, "start_time": start.isoformat()},
        format="json",
    )
    assert resp.status_code == 404
    assert resp.data["detail"] == SERVICE_NOT_FOUND

    # inactive service
    service.is_active = False
    service.save()
    resp = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start.isoformat()},
        format="json",
    )
    assert resp.status_code == 404
    assert resp.data["detail"] == SERVICE_NOT_FOUND

    # non-approved business
    service.is_active = True
    service.save()
    biz = service.business
    biz.status = Business.Status.PENDING
    biz.save()
    resp = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start.isoformat()},
        format="json",
    )
    assert resp.status_code == 404
    assert resp.data["detail"] == SERVICE_NOT_FOUND


@pytest.mark.django_db
def test_lock_context_manager():
    server = fakeredis.FakeServer()
    fake = fakeredis.FakeRedis(server=server)
    dt = datetime.datetime(2026, 1, 1, 0, 0, tzinfo=datetime.timezone.utc)
    with appointment_lock(5, dt, redis_client=fake) as lock:
        assert lock.acquired is True
        assert fake.get(lock.key) is not None
    assert fake.get(f"lock:appointment:5:{dt.isoformat()}") is None

    # conflict
    fake.set("lock:appointment:6:2026-01-01T00:00:00+00:00", "x")
    with appointment_lock(6, dt, redis_client=fake) as lock:
        assert lock.acquired is False


@pytest.mark.django_db
def test_booking_day_off_and_blocked_time(client, customer, approved_business, service):
    future_date, gregorian = future_date_with_wh(approved_business)
    from apps.scheduling.models import DayOff, BlockedTime

    login(client, "cust@test.com")
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    start_iso = start.isoformat()

    # day off
    DayOff.objects.create(business=approved_business, date=gregorian)
    resp = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start_iso},
        format="json",
    )
    assert resp.status_code == 400
    assert resp.data["detail"] == APPOINTMENT_SLOT_NOT_AVAILABLE

    DayOff.objects.all().delete()

    # blocked time covering the slot
    bs = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    be = bs + datetime.timedelta(minutes=30)
    BlockedTime.objects.create(business=approved_business, start_time=bs, end_time=be)
    resp = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start_iso},
        format="json",
    )
    assert resp.status_code == 400
    assert resp.data["detail"] == APPOINTMENT_SLOT_NOT_AVAILABLE


@pytest.mark.django_db(transaction=True)
def test_cancel_makes_slot_bookable_again(client, customer, approved_business, service):
    future_date, gregorian = future_date_with_wh(approved_business)
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    start_iso = start.isoformat()
    login(client, "cust@test.com")

    resp = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start_iso},
        format="json",
    )
    assert resp.status_code == 201
    appt_id = resp.data["id"]

    # prime slot cache
    client.get(f"/api/v1/services/{service.pk}/slots/?date={future_date}")
    key = f"slots:{service.pk}:{gregorian.isoformat()}"
    assert cache.get(key) is not None

    resp = client.post(
        f"/api/v1/appointments/{appt_id}/cancel/", {"cancel_reason": "busy"}, format="json"
    )
    assert resp.status_code == 200
    assert resp.data["status"] == "CANCELLED"
    assert cache.get(key) is None

    # same slot bookable again
    resp = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start_iso},
        format="json",
    )
    assert resp.status_code == 201


@pytest.mark.django_db
def test_api_persian_message_offset_and_utc(client, customer, approved_business, service):
    future_date, gregorian = future_date_with_wh(approved_business)
    # invalid jalali date -> 400 with Persian message
    resp = client.get(f"/api/v1/services/{service.pk}/slots/?date=1405-13-40")
    assert resp.status_code == 400
    assert resp.data["detail"] == INVALID_JALALI_DATE

    login(client, "cust@test.com")
    # past booking -> Persian message
    past_start = datetime.datetime(2020, 1, 1, 9, 0, tzinfo=TEHRAN)
    resp = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": past_start.isoformat()},
        format="json",
    )
    assert resp.status_code == 400
    assert resp.data["detail"] == APPOINTMENT_START_IN_PAST

    # valid booking -> Tehran offset in output, UTC in DB
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    resp = client.post(
        "/api/v1/appointments/",
        {"service": service.pk, "start_time": start.isoformat()},
        format="json",
    )
    assert resp.status_code == 201
    assert "+03:30" in resp.data["start_time"]
    appt = Appointment.objects.get(pk=resp.data["id"])
    assert appt.start_time.utcoffset().total_seconds() == 0
