'''Appointment and slot services.'''

import datetime
import logging

from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, PermissionDenied

from apps.businesses.models import Business
from apps.common.jalali import (
    TEHRAN,
    format_jalali_date,
    format_jalali_datetime,
    iranian_weekday,
    parse_jalali_date,
    to_tehran_date,
)
from apps.common.messages import (
    APPOINTMENT_NOT_CONFIRMED,
    APPOINTMENT_NOT_FOUND,
    APPOINTMENT_NOT_PENDING,
    APPOINTMENT_SLOT_NOT_AVAILABLE,
    APPOINTMENT_START_IN_PAST,
    CANNOT_CANCEL_APPOINTMENT,
    INVALID_APPOINTMENT_TRANSITION,
    PAYMENT_DEADLINE_EXPIRED,
    PERMISSION_DENIED,
    SERVICE_NOT_FOUND,
    SLOT_BEING_BOOKED,
)
from apps.scheduling.models import BlockedTime, DayOff, WorkingHour
from .locks import acquire_lock, release_lock
from .models import Appointment
from apps.services.models import Service

logger = logging.getLogger(__name__)


# Custom API exceptions mapped to status codes.
class ServiceNotFoundError(APIException):
    status_code = 404
    default_detail = SERVICE_NOT_FOUND
    default_code = "service_not_found"


class AppointmentSlotNotAvailableError(APIException):
    status_code = 400
    default_detail = APPOINTMENT_SLOT_NOT_AVAILABLE
    default_code = "appointment_slot_not_available"


class AppointmentStartInPastError(APIException):
    status_code = 400
    default_detail = APPOINTMENT_START_IN_PAST
    default_code = "appointment_start_in_past"


class SlotBeingBookedError(APIException):
    status_code = 409
    default_detail = SLOT_BEING_BOOKED
    default_code = "slot_being_booked"


class InvalidAppointmentTransitionError(APIException):
    status_code = 400
    default_detail = INVALID_APPOINTMENT_TRANSITION
    default_code = "invalid_appointment_transition"


class PaymentDeadlineExpiredError(APIException):
    status_code = 400
    default_detail = PAYMENT_DEADLINE_EXPIRED
    default_code = "payment_deadline_expired"


class AppointmentNotPendingError(APIException):
    status_code = 400
    default_detail = APPOINTMENT_NOT_PENDING
    default_code = "appointment_not_pending"


class AppointmentNotConfirmedError(APIException):
    status_code = 400
    default_detail = APPOINTMENT_NOT_CONFIRMED
    default_code = "appointment_not_confirmed"


class CannotCancelAppointmentError(APIException):
    status_code = 400
    default_detail = CANNOT_CANCEL_APPOINTMENT
    default_code = "cannot_cancel_appointment"


def compute_slots(service, jalali_date_str):
    '''Return a list of bookable slot dicts for service on a Jalali date.

    Each dict contains start_time, end_time (Tehran-aware datetimes)
    and start_time_jalali, end_time_jalali (strings).
    '''
    gregorian_date = parse_jalali_date(jalali_date_str)

    business = service.business

    # 1. Service must be active and business approved.
    if not service.is_active:
        return []
    if business.status != Business.Status.APPROVED:
        return []

    # 2. Day off -> empty.
    if DayOff.objects.filter(business=business, date=gregorian_date).exists():
        return []

    # 3. Working hours for the Iranian weekday.
    weekday = iranian_weekday(gregorian_date)
    working_hours = WorkingHour.objects.filter(
        business=business, weekday=weekday
    ).order_by("start_time")
    if not working_hours.exists():
        return []

    duration = datetime.timedelta(minutes=service.duration_minutes)

    day_start = datetime.datetime.combine(gregorian_date, datetime.time.min, tzinfo=TEHRAN)
    day_end = day_start + datetime.timedelta(days=1)

    # Blocked times overlapping the day.
    blocked_qs = BlockedTime.objects.filter(
        business=business,
        start_time__lt=day_end,
        end_time__gt=day_start,
    )
    blocked_ranges = [(bt.start_time, bt.end_time) for bt in blocked_qs]

    # Active appointments of this service on the same Tehran day.
    appt_qs = Appointment.objects.filter(
        service=service,
        status__in=[Appointment.Status.PENDING, Appointment.Status.CONFIRMED],
        start_time__gte=day_start,
        start_time__lt=day_end,
    )
    appointments = list(appt_qs)

    now = timezone.now()

    slots = []
    for wh in working_hours:
        wh_start = datetime.datetime.combine(gregorian_date, wh.start_time, tzinfo=TEHRAN)
        wh_end = datetime.datetime.combine(gregorian_date, wh.end_time, tzinfo=TEHRAN)

        cursor = wh_start
        while True:
            slot_end = cursor + duration
            if slot_end > wh_end:
                break

            slot_start = cursor

            # Overlap with blocked times.
            blocked_overlap = any(
                slot_start < bt_end and bt_start < slot_end
                for bt_start, bt_end in blocked_ranges
            )

            # Overlap with active appointments.
            appt_overlap = any(
                slot_start < appt.end_time and appt.start_time < slot_end
                for appt in appointments
            )

            # Past check.
            past = slot_start <= now

            if not blocked_overlap and not appt_overlap and not past:
                slots.append(
                    {
                        "start_time": slot_start,
                        "end_time": slot_end,
                        "start_time_jalali": format_jalali_datetime(slot_start),
                        "end_time_jalali": format_jalali_datetime(slot_end),
                    }
                )

            cursor = cursor + duration

    slots.sort(key=lambda s: s["start_time"])
    return slots


def _invalidate_slot_cache_for(service_id, gregorian_date):
    cache.delete("slots:{}:{}".format(service_id, gregorian_date.isoformat()))
    cache.delete_pattern("slots:{}:*".format(service_id))


def _schedule_invalidation(service_id, gregorian_date):
    transaction.on_commit(
        lambda: _invalidate_slot_cache_for(service_id, gregorian_date)
    )


def _safe_call(func, *args, **kwargs):
    '''Call a task scheduling function; broker errors must not break callers.'''
    try:
        return func(*args, **kwargs)
    except Exception:
        logger.exception("Failed to schedule appointment email task.")
        return None


def _schedule_booking_emails(appointment):
    '''Schedule the confirmation email and the 24-hour reminder after commit.'''
    from . import tasks as appointment_tasks

    appointment_id = appointment.pk
    transaction.on_commit(
        lambda: _safe_call(
            appointment_tasks.send_booking_confirmation_email.delay,
            appointment_id,
        )
    )

    reminder_time = appointment.start_time - datetime.timedelta(hours=24)
    if reminder_time > timezone.now():
        transaction.on_commit(
            lambda eta=reminder_time: _safe_call(
                appointment_tasks.send_appointment_reminder.apply_async,
                args=[appointment_id],
                eta=eta,
            )
        )


def _schedule_status_email(appointment):
    '''Schedule the status-change email after commit.'''
    from . import tasks as appointment_tasks

    appointment_id = appointment.pk
    transaction.on_commit(
        lambda: _safe_call(
            appointment_tasks.send_status_change_email.delay,
            appointment_id,
        )
    )


def _is_admin(user):
    return bool(getattr(user, "is_staff", False))


def _business_owner(business):
    return getattr(business, "owner", None)


def _can_manage_appointment(user, appointment):
    if _is_admin(user):
        return True
    if getattr(appointment, "user_id", None) == getattr(user, "pk", None):
        # appointment owner can cancel/pay; management actions checked separately
        pass
    business = appointment.business
    return _business_owner(business) == user


def book_appointment(user, service, start_time, note=""):
    # 1. Service must be active and business approved.
    try:
        service = Service.objects.get(pk=service.pk)
    except Service.DoesNotExist:
        raise ServiceNotFoundError()

    if not service.is_active or service.business.status != Business.Status.APPROVED:
        raise ServiceNotFoundError()

    # 2. start_time must be aware and in the future.
    if getattr(start_time, "tzinfo", None) is None:
        start_time = start_time.replace(tzinfo=TEHRAN)
    now = timezone.now()
    if start_time <= now:
        raise AppointmentStartInPastError()

    # 3. end_time
    end_time = start_time + datetime.timedelta(minutes=service.duration_minutes)
    tehran_date = to_tehran_date(start_time)
    jalali_date = format_jalali_date(tehran_date)

    # 4. Acquire the lock before any slot query for this service and start time.
    start_utc = start_time.astimezone(datetime.timezone.utc)
    client, key, token = acquire_lock(service.id, start_utc)
    if client is None:
        raise SlotBeingBookedError()

    gregorian_date = tehran_date
    try:
        # 5. Verify bookable slot.
        slots = compute_slots(service, jalali_date)
        if not any(s["start_time"] == start_time for s in slots):
            overlapping = Appointment.objects.filter(
                service=service,
                status__in=[
                    Appointment.Status.PENDING,
                    Appointment.Status.CONFIRMED,
                ],
                start_time__lt=end_time,
                end_time__gt=start_time,
            ).exists()
            if overlapping:
                raise SlotBeingBookedError()
            raise AppointmentSlotNotAvailableError()

        with transaction.atomic():
            # a. select_for_update on service row
            locked_service = Service.objects.select_for_update().get(pk=service.pk)
            if (
                not locked_service.is_active
                or locked_service.business.status != Business.Status.APPROVED
            ):
                raise ServiceNotFoundError()

            # b. re-validate the slot inside the transaction
            locked_slots = compute_slots(locked_service, jalali_date)
            if not any(s["start_time"] == start_time for s in locked_slots):
                overlapping = Appointment.objects.filter(
                    service=locked_service,
                    status__in=[
                        Appointment.Status.PENDING,
                        Appointment.Status.CONFIRMED,
                    ],
                    start_time__lt=end_time,
                    end_time__gt=start_time,
                ).exists()
                if overlapping:
                    raise SlotBeingBookedError()
                raise AppointmentSlotNotAvailableError()

            # c. create appointment
            try:
                appointment = Appointment.objects.create(
                    user=user,
                    business=locked_service.business,
                    service=locked_service,
                    start_time=start_time,
                    end_time=end_time,
                    status=Appointment.Status.PENDING,
                    price=locked_service.price,
                    duration_minutes=locked_service.duration_minutes,
                    note=note or "",
                    payment_deadline=now + datetime.timedelta(minutes=15),
                )
            except IntegrityError:
                raise SlotBeingBookedError()

            # schedule invalidation and emails after commit
            _schedule_invalidation(locked_service.id, gregorian_date)
            _schedule_booking_emails(appointment)
            return appointment
    finally:
        release_lock(client, key, token)


def pay_appointment(appointment, user):
    if appointment.user_id != user.pk:
        raise PermissionDenied(detail=PERMISSION_DENIED)

    if appointment.status != Appointment.Status.PENDING:
        raise AppointmentNotPendingError()

    now = timezone.now()
    if now >= appointment.payment_deadline:
        raise PaymentDeadlineExpiredError()

    with transaction.atomic():
        locked = Appointment.objects.select_for_update().get(pk=appointment.pk)
        if locked.status != Appointment.Status.PENDING:
            raise AppointmentNotPendingError()
        locked.status = Appointment.Status.CONFIRMED
        locked.save(update_fields=["status", "updated_at"])
        appointment.refresh_from_db()
        _schedule_invalidation(
            appointment.service_id, to_tehran_date(appointment.start_time)
        )
        _schedule_status_email(appointment)
    return appointment


def cancel_appointment(appointment, user, cancel_reason=""):
    # allowed actors
    allowed = False
    if _is_admin(user):
        allowed = True
    elif appointment.user_id == user.pk:
        allowed = True
    elif appointment.business.owner_id == user.pk:
        allowed = True
    if not allowed:
        raise PermissionDenied(detail=PERMISSION_DENIED)

    if appointment.status not in (
        Appointment.Status.PENDING,
        Appointment.Status.CONFIRMED,
    ):
        raise InvalidAppointmentTransitionError()

    now = timezone.now()
    if appointment.start_time <= now:
        raise CannotCancelAppointmentError()

    # For CONFIRMED, start must be future (already checked above).
    with transaction.atomic():
        locked = Appointment.objects.select_for_update().get(pk=appointment.pk)
        if locked.status not in (
            Appointment.Status.PENDING,
            Appointment.Status.CONFIRMED,
        ):
            raise InvalidAppointmentTransitionError()
        if locked.start_time <= now:
            raise CannotCancelAppointmentError()
        locked.status = Appointment.Status.CANCELLED
        locked.cancel_reason = cancel_reason or ""
        locked.save(update_fields=["status", "cancel_reason", "updated_at"])
        appointment.refresh_from_db()
        _schedule_invalidation(
            appointment.service_id, to_tehran_date(appointment.start_time)
        )
        _schedule_status_email(appointment)
    return appointment


def confirm_appointment(appointment, actor):
    if not (_is_admin(actor) or appointment.business.owner_id == actor.pk):
        raise PermissionDenied(detail=PERMISSION_DENIED)

    if appointment.status != Appointment.Status.PENDING:
        raise AppointmentNotPendingError()

    with transaction.atomic():
        locked = Appointment.objects.select_for_update().get(pk=appointment.pk)
        if locked.status != Appointment.Status.PENDING:
            raise AppointmentNotPendingError()
        locked.status = Appointment.Status.CONFIRMED
        locked.save(update_fields=["status", "updated_at"])
        appointment.refresh_from_db()
        _schedule_invalidation(
            appointment.service_id, to_tehran_date(appointment.start_time)
        )
        _schedule_status_email(appointment)
    return appointment


def reject_appointment(appointment, actor, reason=""):
    if not (_is_admin(actor) or appointment.business.owner_id == actor.pk):
        raise PermissionDenied(detail=PERMISSION_DENIED)

    if appointment.status != Appointment.Status.PENDING:
        raise AppointmentNotPendingError()

    with transaction.atomic():
        locked = Appointment.objects.select_for_update().get(pk=appointment.pk)
        if locked.status != Appointment.Status.PENDING:
            raise AppointmentNotPendingError()
        locked.status = Appointment.Status.REJECTED
        locked.cancel_reason = reason or ""
        locked.save(update_fields=["status", "cancel_reason", "updated_at"])
        appointment.refresh_from_db()
        _schedule_invalidation(
            appointment.service_id, to_tehran_date(appointment.start_time)
        )
        _schedule_status_email(appointment)
    return appointment


def complete_appointment(appointment, actor):
    if not (_is_admin(actor) or appointment.business.owner_id == actor.pk):
        raise PermissionDenied(detail=PERMISSION_DENIED)

    if appointment.status != Appointment.Status.CONFIRMED:
        raise AppointmentNotConfirmedError()

    if appointment.start_time > timezone.now():
        raise InvalidAppointmentTransitionError()

    with transaction.atomic():
        locked = Appointment.objects.select_for_update().get(pk=appointment.pk)
        if locked.status != Appointment.Status.CONFIRMED:
            raise AppointmentNotConfirmedError()
        if locked.start_time > timezone.now():
            raise InvalidAppointmentTransitionError()
        locked.status = Appointment.Status.COMPLETED
        locked.save(update_fields=["status", "updated_at"])
        appointment.refresh_from_db()
        _schedule_invalidation(
            appointment.service_id, to_tehran_date(appointment.start_time)
        )
        _schedule_status_email(appointment)
    return appointment


def no_show_appointment(appointment, actor):
    if not (_is_admin(actor) or appointment.business.owner_id == actor.pk):
        raise PermissionDenied(detail=PERMISSION_DENIED)

    if appointment.status != Appointment.Status.CONFIRMED:
        raise AppointmentNotConfirmedError()

    if appointment.start_time > timezone.now():
        raise InvalidAppointmentTransitionError()

    with transaction.atomic():
        locked = Appointment.objects.select_for_update().get(pk=appointment.pk)
        if locked.status != Appointment.Status.CONFIRMED:
            raise AppointmentNotConfirmedError()
        if locked.start_time > timezone.now():
            raise InvalidAppointmentTransitionError()
        locked.status = Appointment.Status.NO_SHOW
        locked.save(update_fields=["status", "updated_at"])
        appointment.refresh_from_db()
        _schedule_invalidation(
            appointment.service_id, to_tehran_date(appointment.start_time)
        )
        _schedule_status_email(appointment)
    return appointment


def get_appointment_or_404(pk):
    try:
        return Appointment.objects.select_related("user", "business", "service").get(
            pk=pk
        )
    except (Appointment.DoesNotExist, ValueError):
        raise NotFound(detail=APPOINTMENT_NOT_FOUND)
