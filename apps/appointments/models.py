from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.businesses.models import Business
from apps.services.models import Service


class Appointment(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        CONFIRMED = "CONFIRMED", "Confirmed"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"
        COMPLETED = "COMPLETED", "Completed"
        NO_SHOW = "NO_SHOW", "No show"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="appointments"
    )
    business = models.ForeignKey(
        Business, on_delete=models.PROTECT, related_name="appointments"
    )
    service = models.ForeignKey(
        Service, on_delete=models.PROTECT, related_name="appointments"
    )
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    price = models.DecimalField(max_digits=10, decimal_places=0)
    duration_minutes = models.PositiveSmallIntegerField()
    note = models.TextField(blank=True)
    cancel_reason = models.CharField(max_length=255, blank=True)
    payment_deadline = models.DateTimeField()
    reminder_sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=models.F("start_time")),
                name="appointment_end_after_start",
            ),
            models.UniqueConstraint(
                fields=["service", "start_time"],
                condition=Q(status__in=["PENDING", "CONFIRMED"]),
                name="unique_active_appointment_slot",
            ),
        ]
        indexes = [
            models.Index(
                fields=["service", "start_time"], name="appt_service_start_idx"
            ),
            models.Index(fields=["user", "start_time"], name="appt_user_start_idx"),
            models.Index(
                fields=["status", "payment_deadline"], name="appt_status_deadline_idx"
            ),
        ]
        ordering = ["-start_time"]

    def __str__(self):
        return f"{self.user} {self.service} {self.start_time}"
