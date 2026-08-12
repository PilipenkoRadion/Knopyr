import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "main_kronyr.settings")

app = Celery("main_kronyr")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    "refresh-all-telegram-stats-hourly": {
        "task": "functions_kronyr.tasks.refresh_all_stats",
        "schedule": crontab(minute=0), 
    },
}
