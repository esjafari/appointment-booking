from django.contrib import admin

from .models import BlockedTime, DayOff, WorkingHour


@admin.register(WorkingHour)
class WorkingHourAdmin(admin.ModelAdmin):
    list_display = ("business", "weekday", "start_time", "end_time")
    list_filter = ("business", "weekday")
    raw_id_fields = ("business",)


@admin.register(DayOff)
class DayOffAdmin(admin.ModelAdmin):
    list_display = ("business", "date", "reason")
    list_filter = ("business",)
    raw_id_fields = ("business",)


@admin.register(BlockedTime)
class BlockedTimeAdmin(admin.ModelAdmin):
    list_display = ("business", "start_time", "end_time", "reason")
    list_filter = ("business",)
    raw_id_fields = ("business",)
