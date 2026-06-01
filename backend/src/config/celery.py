from __future__ import annotations

import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("config")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    "harvest-and-extract-nightly": {
        "task": "documents.harvest_and_extract_only",
        "schedule": crontab(minute=0, hour=0),
    },
    "embed-pending-nightly": {
        "task": "documents.embed_pending_documents",
        "schedule": crontab(minute=0, hour=1),
    },
}