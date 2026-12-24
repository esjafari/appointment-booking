'''Create the periodic task that cancels unpaid appointments.'''

from django.db import migrations

PERIODIC_TASK_NAME = "Cancel unpaid appointments"
PERIODIC_TASK = "apps.appointments.tasks.cancel_unpaid_appointment"


def create_beat_schedule(apps, schema_editor):
    IntervalSchedule = apps.get_model("django_celery_beat", "IntervalSchedule")
    PeriodicTask = apps.get_model("django_celery_beat", "PeriodicTask")

    interval, _ = IntervalSchedule.objects.get_or_create(
        every=1, period="minutes"
    )
    task, created = PeriodicTask.objects.get_or_create(
        name=PERIODIC_TASK_NAME,
        defaults={
            "task": PERIODIC_TASK,
            "interval": interval,
            "enabled": True,
        },
    )
    if not created:
        task.task = PERIODIC_TASK
        task.interval = interval
        task.enabled = True
        task.save(update_fields=["task", "interval", "enabled"])


def remove_beat_schedule(apps, schema_editor):
    IntervalSchedule = apps.get_model("django_celery_beat", "IntervalSchedule")
    PeriodicTask = apps.get_model("django_celery_beat", "PeriodicTask")

    PeriodicTask.objects.filter(name=PERIODIC_TASK_NAME).delete()
    interval = IntervalSchedule.objects.filter(every=1, period="minutes").first()
    if interval is not None and not PeriodicTask.objects.filter(
        interval=interval
    ).exists():
        interval.delete()


class Migration(migrations.Migration):

    dependencies = [
        ("appointments", "0001_initial"),
        ("django_celery_beat", "0019_alter_periodictasks_options"),
    ]

    operations = [
        migrations.RunPython(create_beat_schedule, remove_beat_schedule),
    ]
