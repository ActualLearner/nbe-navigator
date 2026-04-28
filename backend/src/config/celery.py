import os

try:
    from celery import Celery
except ImportError:
    app = None
else:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

    app = Celery("config")
    app.config_from_object("django.conf:settings", namespace="CELERY")
    app.autodiscover_tasks()
