from django.contrib import admin

from .models import Appointment


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("user", "business", "service", "start_time", "status")
    list_filter = ("status", "business")
    search_fields = ("user__email", "business__name", "service__name")
    raw_id_fields = ("user", "business", "service")
