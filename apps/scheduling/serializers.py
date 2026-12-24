"""Serializers for working hours, day-offs and blocked times."""

from rest_framework import serializers

from apps.common.jalali import format_jalali_date
from .models import BlockedTime, DayOff, WorkingHour


class WorkingHourSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkingHour
        fields = ("weekday", "start_time", "end_time")

    def validate_weekday(self, value):
        if value < 0 or value > 6:
            raise serializers.ValidationError("weekday out of range")
        return value

    def validate(self, attrs):
        start = attrs.get("start_time")
        end = attrs.get("end_time")
        if start is not None and end is not None and end <= start:
            raise serializers.ValidationError("end_time must be after start_time")
        return attrs


class DayOffSerializer(serializers.ModelSerializer):
    date_jalali = serializers.SerializerMethodField()

    class Meta:
        model = DayOff
        fields = ("id", "date", "date_jalali", "reason")
        read_only_fields = ("id", "date_jalali")

    def get_date_jalali(self, obj) -> str:
        return format_jalali_date(obj.date)


class BlockedTimeSerializer(serializers.ModelSerializer):
    class Meta:
        model = BlockedTime
        fields = ("id", "start_time", "end_time", "reason")
        read_only_fields = ("id",)

    def validate(self, attrs):
        start = attrs.get("start_time")
        end = attrs.get("end_time")
        if start is not None and end is not None and end <= start:
            raise serializers.ValidationError("end_time must be after start_time")
        return attrs