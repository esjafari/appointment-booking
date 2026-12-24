import datetime
import logging
from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from apps.appointments import tasks
from apps.appointments.models import Appointment
from apps.businesses.models import Business, Category
from apps.common.jalali import TEHRAN, iranian_weekday, parse_jalali_date, to_tehran_date
from apps.common.messages import (
    APPOINTMENT_STATUS_LABELS,
    BOOKING_EMAIL_SUBJECT,
    PAYMENT_DEADLINE_CANCELLED_REASON,
    REMINDER_EMAIL_SUBJECT,
    STATUS_EMAIL_SUBJECT,
)
from apps.scheduling.models import WorkingHour
from apps.services.models import Service

User = get_user_model()


@pytest.fixture(autouse=True)
def locmem_email_and_cache(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    cache.clear()
    mail.outbox = []
    yield
    cache.clear()
    mail.outbox = []


@pytest.fixture
def client():
    return APIClient()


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


def make_appointment(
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


@pytest.mark.django_db
def test_booking_confirmation_email_task(caplog, customer, approved_business, service):
    start = timezone.now() + datetime.timedelta(days=3)
    appointment = make_appointment(service, customer, start)

    with caplog.at_level(logging.WARNING):
        tasks.send_booking_confirmation_email.apply(args=[appointment.pk])
    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    assert message.to == [customer.email]
    assert message.subject == BOOKING_EMAIL_SUBJECT
    assert service.name in message.body
    assert approved_business.name in message.body
    assert customer.full_name in message.body
    assert str(appointment.pk) in message.body

    # missing appointment: no email and no error
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        tasks.send_booking_confirmation_email.apply(args=[999999])
    assert len(mail.outbox) == 1
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert any(r.levelno == logging.WARNING for r in caplog.records)


@pytest.mark.django_db
def test_status_change_email_task(customer, approved_business, service):
    start = timezone.now() + datetime.timedelta(days=3)
    appointment = make_appointment(
        service,
        customer,
        start,
        status=Appointment.Status.CANCELLED,
        cancel_reason="busy",
    )
    tasks.send_status_change_email.apply(args=[appointment.pk])
    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    assert message.to == [customer.email]
    assert message.subject == STATUS_EMAIL_SUBJECT
    assert APPOINTMENT_STATUS_LABELS["CANCELLED"] in message.body
    assert "busy" in message.body
    assert service.name in message.body
    assert approved_business.name in message.body

    mail.outbox = []
    rejected = make_appointment(
        service,
        customer,
        start + datetime.timedelta(hours=1),
        status=Appointment.Status.REJECTED,
        cancel_reason="not available",
    )
    tasks.send_status_change_email.apply(args=[rejected.pk])
    assert len(mail.outbox) == 1
    assert APPOINTMENT_STATUS_LABELS["REJECTED"] in mail.outbox[0].body
    assert "not available" in mail.outbox[0].body

    # missing appointment: no email and no error
    tasks.send_status_change_email.apply(args=[999999])
    assert len(mail.outbox) == 1


@pytest.mark.parametrize(
    "task_name",
    [
        "send_booking_confirmation_email",
        "send_status_change_email",
        "send_appointment_reminder",
    ],
)
def test_email_task_retry_settings(task_name):
    task = getattr(tasks, task_name)
    assert task.max_retries == 3
    assert task.retry_backoff is True
    assert Exception in task.autoretry_for
    assert hasattr(task, "_orig_run")


@pytest.mark.django_db
def test_email_task_failure_logs_and_raises(caplog, customer, approved_business, service):
    start = timezone.now() + datetime.timedelta(days=3)
    appointment = make_appointment(service, customer, start)

    with caplog.at_level(logging.ERROR):
        with mock.patch(
            "apps.appointments.tasks.send_mail",
            side_effect=RuntimeError("smtp down"),
        ):
            with pytest.raises(Exception):
                tasks.send_booking_confirmation_email.apply(
                    args=[appointment.pk], throw=True
                )
    assert any(
        "Failed to send booking confirmation email" in r.message
        for r in caplog.records
    )
    assert mail.outbox == []


@pytest.mark.django_db
def test_booking_api_succeeds_when_email_scheduling_fails(
    client,
    customer,
    approved_business,
    service,
    django_capture_on_commit_callbacks,
    caplog,
):
    future_date, gregorian = future_date_with_wh(approved_business)
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    login(client, "cust@test.com")

    with caplog.at_level(logging.ERROR):
        with mock.patch(
            "apps.appointments.tasks.send_booking_confirmation_email.delay",
            side_effect=RuntimeError("broker down"),
        ), mock.patch(
            "apps.appointments.tasks.send_appointment_reminder.apply_async",
            side_effect=RuntimeError("broker down"),
        ):
            with django_capture_on_commit_callbacks(execute=True):
                resp = client.post(
                    "/api/v1/appointments/",
                    {"service": service.pk, "start_time": start.isoformat()},
                    format="json",
                )
    assert resp.status_code == 201
    assert Appointment.objects.filter(pk=resp.data["id"]).exists()
    assert any(
        "Failed to schedule appointment email task" in r.message
        for r in caplog.records
    )

    # the email task itself fails with a patched send_mail
    def failing_delay(*args, **kwargs):
        tasks.send_booking_confirmation_email.apply(args=list(args), throw=True)

    start2 = datetime.datetime.combine(gregorian, datetime.time(9, 30), tzinfo=TEHRAN)
    with mock.patch(
        "apps.appointments.tasks.send_mail",
        side_effect=RuntimeError("smtp down"),
    ), mock.patch(
        "apps.appointments.tasks.send_booking_confirmation_email.delay",
        side_effect=failing_delay,
    ), mock.patch(
        "apps.appointments.tasks.send_appointment_reminder.apply_async"
    ):
        with django_capture_on_commit_callbacks(execute=True):
            resp = client.post(
                "/api/v1/appointments/",
                {"service": service.pk, "start_time": start2.isoformat()},
                format="json",
            )
    assert resp.status_code == 201
    assert Appointment.objects.filter(pk=resp.data["id"]).exists()


@pytest.mark.django_db
def test_status_email_scheduled_on_actions(
    client,
    customer,
    owner,
    approved_business,
    service,
    django_capture_on_commit_callbacks,
):
    base = timezone.now() + datetime.timedelta(days=4)

    def check_action(action, api_client, email, appointment):
        login(api_client, email)
        with mock.patch(
            "apps.appointments.tasks.send_status_change_email.delay"
        ) as mock_delay:
            with django_capture_on_commit_callbacks(execute=True):
                resp = api_client.post(
                    f"/api/v1/appointments/{appointment.pk}/{action}/",
                    {},
                    format="json",
                )
        assert resp.status_code == 200, (action, resp.data)
        mock_delay.assert_called_once_with(appointment.pk)

    customer_client = APIClient()
    owner_client = APIClient()

    pay_appt = make_appointment(service, customer, base)
    check_action("pay", customer_client, "cust@test.com", pay_appt)

    confirm_appt = make_appointment(
        service, customer, base + datetime.timedelta(hours=1)
    )
    check_action("confirm", owner_client, "owner@test.com", confirm_appt)

    reject_appt = make_appointment(
        service, customer, base + datetime.timedelta(hours=2)
    )
    check_action("reject", owner_client, "owner@test.com", reject_appt)

    cancel_appt = make_appointment(
        service,
        customer,
        base + datetime.timedelta(hours=3),
        status=Appointment.Status.CONFIRMED,
    )
    check_action("cancel", customer_client, "cust@test.com", cancel_appt)


@pytest.mark.django_db
def test_reminder_task_sends_once(customer, approved_business, service):
    start = timezone.now() + datetime.timedelta(days=2)
    appointment = make_appointment(service, customer, start)

    tasks.send_appointment_reminder.apply(args=[appointment.pk])
    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    assert message.to == [customer.email]
    assert message.subject == REMINDER_EMAIL_SUBJECT
    assert service.name in message.body
    assert approved_business.name in message.body
    appointment.refresh_from_db()
    assert appointment.reminder_sent_at is not None

    # second run sends nothing
    tasks.send_appointment_reminder.apply(args=[appointment.pk])
    assert len(mail.outbox) == 1

    # missing appointment sends nothing
    tasks.send_appointment_reminder.apply(args=[999999])
    assert len(mail.outbox) == 1


@pytest.mark.django_db
@pytest.mark.parametrize("status", ["CANCELLED", "REJECTED", "COMPLETED", "NO_SHOW"])
def test_reminder_task_skips_inactive_statuses(
    customer, approved_business, service, status
):
    start = timezone.now() + datetime.timedelta(days=2)
    appointment = make_appointment(service, customer, start, status=status)

    tasks.send_appointment_reminder.apply(args=[appointment.pk])
    assert mail.outbox == []
    appointment.refresh_from_db()
    assert appointment.reminder_sent_at is None


@pytest.mark.django_db
def test_reminder_task_failed_send_does_not_set_timestamp(
    caplog, customer, approved_business, service
):
    start = timezone.now() + datetime.timedelta(days=2)
    appointment = make_appointment(service, customer, start)

    with caplog.at_level(logging.ERROR):
        with mock.patch(
            "apps.appointments.tasks.send_mail",
            side_effect=RuntimeError("smtp down"),
        ):
            with pytest.raises(Exception):
                tasks.send_appointment_reminder.apply(
                    args=[appointment.pk], throw=True
                )
    appointment.refresh_from_db()
    assert appointment.reminder_sent_at is None
    assert mail.outbox == []
    assert any(
        "Failed to send reminder email" in r.message for r in caplog.records
    )


@pytest.mark.django_db
def test_reminder_scheduling_on_booking(
    client,
    customer,
    approved_business,
    service,
    django_capture_on_commit_callbacks,
):
    future_date, gregorian = future_date_with_wh(approved_business)
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    login(client, "cust@test.com")

    with mock.patch(
        "apps.appointments.tasks.send_booking_confirmation_email.delay"
    ) as mock_confirmation, mock.patch(
        "apps.appointments.tasks.send_appointment_reminder.apply_async"
    ) as mock_reminder:
        with django_capture_on_commit_callbacks(execute=True):
            resp = client.post(
                "/api/v1/appointments/",
                {"service": service.pk, "start_time": start.isoformat()},
                format="json",
            )
    assert resp.status_code == 201
    appointment_id = resp.data["id"]
    mock_confirmation.assert_called_once_with(appointment_id)
    mock_reminder.assert_called_once()
    _, kwargs = mock_reminder.call_args
    assert kwargs["args"] == [appointment_id]
    assert kwargs["eta"] == start - datetime.timedelta(hours=24)


@pytest.mark.django_db
def test_booking_tasks_scheduled_after_commit(
    client,
    customer,
    approved_business,
    service,
    django_capture_on_commit_callbacks,
):
    future_date, gregorian = future_date_with_wh(approved_business)
    start = datetime.datetime.combine(gregorian, datetime.time(9, 0), tzinfo=TEHRAN)
    login(client, "cust@test.com")

    with mock.patch(
        "apps.appointments.tasks.send_booking_confirmation_email.delay"
    ) as mock_confirmation, mock.patch(
        "apps.appointments.tasks.send_appointment_reminder.apply_async"
    ) as mock_reminder:
        with django_capture_on_commit_callbacks(execute=False) as callbacks:
            resp = client.post(
                "/api/v1/appointments/",
                {"service": service.pk, "start_time": start.isoformat()},
                format="json",
            )
        assert resp.status_code == 201
        assert mock_confirmation.call_count == 0
        assert mock_reminder.call_count == 0
        assert len(callbacks) > 0
        for callback in callbacks:
            callback()
        mock_confirmation.assert_called_once_with(resp.data["id"])
        mock_reminder.assert_called_once()


@pytest.mark.django_db
def test_reminder_not_scheduled_within_24_hours(
    client,
    customer,
    approved_business,
    service,
    django_capture_on_commit_callbacks,
):
    now_tehran = timezone.now().astimezone(TEHRAN)
    start = now_tehran + datetime.timedelta(minutes=30)
    minutes_to_add = (30 - start.minute % 30) % 30
    start = (start + datetime.timedelta(minutes=minutes_to_add)).replace(
        second=0, microsecond=0
    )
    if start.time() > datetime.time(23, 0):
        next_day = (start + datetime.timedelta(days=1)).date()
        start = datetime.datetime.combine(next_day, datetime.time(0, 0), tzinfo=TEHRAN)

    weekday = iranian_weekday(start.date())
    WorkingHour.objects.create(
        business=approved_business,
        weekday=weekday,
        start_time=datetime.time(0, 0),
        end_time=datetime.time(23, 59),
    )

    login(client, "cust@test.com")
    with mock.patch(
        "apps.appointments.tasks.send_booking_confirmation_email.delay"
    ) as mock_confirmation, mock.patch(
        "apps.appointments.tasks.send_appointment_reminder.apply_async"
    ) as mock_reminder:
        with django_capture_on_commit_callbacks(execute=True):
            resp = client.post(
                "/api/v1/appointments/",
                {"service": service.pk, "start_time": start.isoformat()},
                format="json",
            )
    assert resp.status_code == 201, resp.data
    mock_confirmation.assert_called_once_with(resp.data["id"])
    mock_reminder.assert_not_called()


@pytest.mark.django_db
def test_cancel_unpaid_appointment(
    customer, approved_business, service, django_capture_on_commit_callbacks
):
    now = timezone.now()
    expired_deadline = now - datetime.timedelta(minutes=5)
    future_deadline = now + datetime.timedelta(minutes=10)
    base = now + datetime.timedelta(days=2)

    expired_pending = make_appointment(
        service,
        customer,
        base,
        status=Appointment.Status.PENDING,
        payment_deadline=expired_deadline,
    )
    confirmed_expired = make_appointment(
        service,
        customer,
        base + datetime.timedelta(hours=1),
        status=Appointment.Status.CONFIRMED,
        payment_deadline=expired_deadline,
    )
    pending_future = make_appointment(
        service,
        customer,
        base + datetime.timedelta(hours=2),
        status=Appointment.Status.PENDING,
        payment_deadline=future_deadline,
    )
    rejected_expired = make_appointment(
        service,
        customer,
        base + datetime.timedelta(hours=3),
        status=Appointment.Status.REJECTED,
        payment_deadline=expired_deadline,
    )
    completed_expired = make_appointment(
        service,
        customer,
        base + datetime.timedelta(hours=4),
        status=Appointment.Status.COMPLETED,
        payment_deadline=expired_deadline,
    )

    cache_key = "slots:{}:{}".format(
        service.pk, to_tehran_date(expired_pending.start_time).isoformat()
    )
    cache.set(cache_key, {"slots": []}, 60)
    assert cache.get(cache_key) is not None

    with mock.patch(
        "apps.appointments.tasks.send_status_change_email.delay"
    ) as mock_delay:
        with django_capture_on_commit_callbacks(execute=True):
            cancelled = tasks.cancel_unpaid_appointment()
        assert cancelled == 1
        mock_delay.assert_called_once_with(expired_pending.pk)

        expired_pending.refresh_from_db()
        assert expired_pending.status == Appointment.Status.CANCELLED
        assert expired_pending.cancel_reason == PAYMENT_DEADLINE_CANCELLED_REASON
        assert cache.get(cache_key) is None

        confirmed_expired.refresh_from_db()
        pending_future.refresh_from_db()
        rejected_expired.refresh_from_db()
        completed_expired.refresh_from_db()
        assert confirmed_expired.status == Appointment.Status.CONFIRMED
        assert pending_future.status == Appointment.Status.PENDING
        assert rejected_expired.status == Appointment.Status.REJECTED
        assert rejected_expired.cancel_reason == ""
        assert completed_expired.status == Appointment.Status.COMPLETED

        # a second run cancels nothing and sends no extra email
        with django_capture_on_commit_callbacks(execute=True):
            cancelled_again = tasks.cancel_unpaid_appointment()
        assert cancelled_again == 0
        mock_delay.assert_called_once_with(expired_pending.pk)


@pytest.mark.django_db
def test_beat_schedule_exists():
    from django_celery_beat.models import PeriodicTask

    task = PeriodicTask.objects.get(
        task="apps.appointments.tasks.cancel_unpaid_appointment"
    )
    assert task.name == "Cancel unpaid appointments"
    assert task.enabled is True
    assert task.interval.every == 1
    assert task.interval.period == "minutes"
