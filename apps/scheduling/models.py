from django.db import models
from django.db.models import Q

from apps.businesses.models import Business


class WorkingHour(models.Model):
    business = models.ForeignKey(
        Business, on_delete=models.CASCADE, related_name="working_hours"
    )
    weekday = models.PositiveSmallIntegerField()
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(weekday__gte=0, weekday__lte=6),
                name="workinghour_weekday_range",
            ),
            models.CheckConstraint(
                condition=Q(end_time__gt=models.F("start_time")),
                name="workinghour_end_after_start",
            ),
        ]

    def __str__(self):
        return f"{self.business} {self.weekday} {self.start_time}-{self.end_time}"


class DayOff(models.Model):
    business = models.ForeignKey(
        Business, on_delete=models.CASCADE, related_name="days_off"
    )
    date = models.DateField()
    reason = models.CharField(max_length=255, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["business", "date"], name="unique_dayoff_per_business_date"
            ),
        ]

    def __str__(self):
        return f"{self.business} {self.date}"


class BlockedTime(models.Model):
    business = models.ForeignKey(
        Business, on_delete=models.CASCADE, related_name="blocked_times"
    )
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    reason = models.CharField(max_length=255, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=models.F("start_time")),
                name="blockedtime_end_after_start",
            ),
        ]

    def __str__(self):
        return f"{self.business} {self.start_time}-{self.end_time}"
