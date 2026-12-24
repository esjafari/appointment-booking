'''Celery tasks and email helpers for appointments.'''

import logging

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from apps.common.jalali import format_jalali_datetime
from apps.common.messages import (
    APPOINTMENT_STATUS_LABELS,
    BOOKING_EMAIL_BODY,
    BOOKING_EMAIL_SUBJECT,
    PAYMENT_DEADLINE_CANCELLED_REASON,
    REMINDER_EMAIL_BODY,
    REMINDER_EMAIL_SUBJECT,
    STATUS_EMAIL_BODY,
    STATUS_EMAIL_REASON_LINE,
    STATUS_EMAIL_SUBJECT,
)

from .models import Appointment

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = (Appointment.Status.PENDING, Appointment.Status.CONFIRMED)


def _send_email(subject, body, recipient):
    send_mail(
        subject,
        body,
        settings.DEFAULT_FROM_EMAIL,
        [recipient],
        fail_silently=False,
    )


def _format_jalali_start(appointment):
    return format_jalali_datetime(appointment.start_time)


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def send_booking_confirmation_email(appointment_id):
    '''Send the booking confirmation email for one appointment.'''
    appointment = (
        Appointment.objects.select_related("user", "business", "service")
        .filter(pk=appointment_id)
        .first()
    )
    if appointment is None:
        logger.warning(
            "Appointment %s not found for booking confirmation email.",
            appointment_id,
        )
        return

    body = BOOKING_EMAIL_BODY.format(
        full_name=appointment.user.full_name,
        business_name=appointment.business.name,
        service_name=appointment.service.name,
        start_time_jalali=_format_jalali_start(appointment),
        price=appointment.price,
        appointment_id=appointment.pk,
    )
    try:
        _send_email(
            BOOKING_EMAIL_SUBJECT, body, appointment.user.email
        )
    except Exception:
        logger.exception(
            "Failed to send booking confirmation email for appointment %s.",
            appointment_id,
        )
        raise


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def send_status_change_email(appointment_id):
    '''Send an email with the current appointment status.'''
    appointment = (
        Appointment.objects.select_related("user", "business", "service")
        .filter(pk=appointment_id)
        .first()
    )
    if appointment is None:
        logger.warning(
            "Appointment %s not found for status change email.",
            appointment_id,
        )
        return

    cancel_reason = (appointment.cancel_reason or "").strip()
    reason_line = (
        STATUS_EMAIL_REASON_LINE.format(reason=cancel_reason) if cancel_reason else ""
    )
    body = STATUS_EMAIL_BODY.format(
        full_name=appointment.user.full_name,
        business_name=appointment.business.name,
        service_name=appointment.service.name,
        start_time_jalali=_format_jalali_start(appointment),
        status_label=APPOINTMENT_STATUS_LABELS.get(
            appointment.status, appointment.status
        ),
        reason_line=reason_line,
    )
    try:
        _send_email(STATUS_EMAIL_SUBJECT, body, appointment.user.email)
    except Exception:
        logger.exception(
            "Failed to send status change email for appointment %s.",
            appointment_id,
        )
        raise


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def send_appointment_reminder(appointment_id):
    '''Send the 24-hour reminder email once for an active appointment.'''
    with transaction.atomic():
        appointment = (
            Appointment.objects.select_for_update()
            .select_related("user", "business", "service")
            .filter(pk=appointment_id)
            .first()
        )
        if appointment is None:
            logger.warning(
                "Appointment %s not found for reminder email.", appointment_id
            )
            return
        if appointment.status not in ACTIVE_STATUSES:
            return
        if appointment.reminder_sent_at is not None:
            return

        body = REMINDER_EMAIL_BODY.format(
            full_name=appointment.user.full_name,
            business_name=appointment.business.name,
            service_name=appointment.service.name,
            start_time_jalali=_format_jalali_start(appointment),
        )
        try:
            _send_email(REMINDER_EMAIL_SUBJECT, body, appointment.user.email)
        except Exception:
            logger.exception(
                "Failed to send reminder email for appointment %s.",
                appointment_id,
            )
            raise

        appointment.reminder_sent_at = timezone.now()
        appointment.save(update_fields=["reminder_sent_at", "updated_at"])


@shared_task
def cancel_unpaid_appointment():
    '''Cancel every PENDING appointment whose payment deadline has passed.

    Returns the number of cancelled appointments.
    '''
    from apps.common.jalali import to_tehran_date

    from .services import _invalidate_slot_cache_for, _schedule_status_email

    now = timezone.now()
    candidate_ids = list(
        Appointment.objects.filter(
            status=Appointment.Status.PENDING,
            payment_deadline__lt=now,
        ).values_list("pk", flat=True)
    )

    cancelled = 0
    for appointment_id in candidate_ids:
        try:
            with transaction.atomic():
                appointment = (
                    Appointment.objects.select_for_update()
                    .select_related("business", "service")
                    .filter(pk=appointment_id)
                    .first()
                )
                if appointment is None:
                    continue
                if appointment.status != Appointment.Status.PENDING:
                    continue
                if appointment.payment_deadline >= timezone.now():
                    continue

                appointment.status = Appointment.Status.CANCELLED
                appointment.cancel_reason = PAYMENT_DEADLINE_CANCELLED_REASON
                appointment.save(
                    update_fields=["status", "cancel_reason", "updated_at"]
                )
                _invalidate_slot_cache_for(
                    appointment.service_id, to_tehran_date(appointment.start_time)
                )
                _schedule_status_email(appointment)
                cancelled += 1
        except Exception:
            logger.exception(
                "Failed to cancel unpaid appointment %s.", appointment_id
            )
            continue
    return cancelled
