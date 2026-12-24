'''Serializers for appointment slots and appointments.'''

from decimal import Decimal

from rest_framework import serializers

from apps.common.jalali import TEHRAN, format_jalali_datetime, format_jalali_date


class SlotSerializer(serializers.Serializer):
    start_time = serializers.DateTimeField()
    end_time = serializers.DateTimeField()
    start_time_jalali = serializers.CharField()
    end_time_jalali = serializers.CharField()


def _tehran_iso(value):
    if value is None:
        return None
    return value.astimezone(TEHRAN).isoformat()


class AppointmentSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    user = serializers.IntegerField(source="user_id", read_only=True)
    business = serializers.IntegerField(source="business_id", read_only=True)
    service = serializers.IntegerField(source="service_id", read_only=True)
    status = serializers.CharField(read_only=True)
    price = serializers.DecimalField(
        max_digits=10, decimal_places=0, read_only=True
    )
    duration_minutes = serializers.IntegerField(read_only=True)
    start_time = serializers.SerializerMethodField()
    end_time = serializers.SerializerMethodField()
    start_time_jalali = serializers.SerializerMethodField()
    end_time_jalali = serializers.SerializerMethodField()
    date_jalali = serializers.SerializerMethodField()
    payment_deadline = serializers.SerializerMethodField()
    note = serializers.CharField(read_only=True, allow_blank=True)
    cancel_reason = serializers.CharField(read_only=True, allow_blank=True)
    reminder_sent_at = serializers.SerializerMethodField()
    created_at = serializers.SerializerMethodField()
    updated_at = serializers.SerializerMethodField()

    def get_start_time(self, obj) -> str:
        return _tehran_iso(obj.start_time)

    def get_end_time(self, obj) -> str:
        return _tehran_iso(obj.end_time)

    def get_start_time_jalali(self, obj) -> str:
        return format_jalali_datetime(obj.start_time)

    def get_end_time_jalali(self, obj) -> str:
        return format_jalali_datetime(obj.end_time)

    def get_date_jalali(self, obj) -> str:
        return format_jalali_date(obj.start_time)

    def get_payment_deadline(self, obj) -> str:
        return _tehran_iso(obj.payment_deadline)

    def get_reminder_sent_at(self, obj) -> str:
        return _tehran_iso(obj.reminder_sent_at)

    def get_created_at(self, obj) -> str:
        return _tehran_iso(obj.created_at)

    def get_updated_at(self, obj) -> str:
        return _tehran_iso(obj.updated_at)


class AppointmentCreateSerializer(serializers.Serializer):
    service = serializers.IntegerField(required=True)
    start_time = serializers.DateTimeField(required=True)
    note = serializers.CharField(required=False, allow_blank=True, default="")


class AdminStatsSerializer(serializers.Serializer):
    users_count = serializers.IntegerField(read_only=True)
    businesses_by_status = serializers.DictField(
        child=serializers.IntegerField(), read_only=True
    )
    appointments_by_status = serializers.DictField(
        child=serializers.IntegerField(), read_only=True
    )
    appointments_today = serializers.IntegerField(read_only=True)
