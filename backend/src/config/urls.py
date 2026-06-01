import hmac
import logging

from django.contrib import admin
from django.conf import settings
from django.http import JsonResponse
from django.urls import path, include
from django.views.decorators.csrf import csrf_exempt

from documents.tasks import (
    embed_pending_documents,
    harvest_and_extract_only,
)

logger = logging.getLogger(__name__)


def health(request):
    return JsonResponse({"status": "ok"})


def _queue_task(task, task_name: str):
    async_result = task.delay()
    return JsonResponse(
        {"status": "queued", "task": task_name, "task_id": async_result.id},
        status=202,
    )


def _check_secret(request):
    expected = settings.SYNC_SECRET
    if not expected:
        return JsonResponse({"detail": "Sync not configured."}, status=503)
    provided = request.headers.get("X-Sync-Secret", "")
    if not hmac.compare_digest(provided, expected):
        return JsonResponse({"detail": "Forbidden."}, status=403)
    return None


@csrf_exempt
def trigger_harvest(request):
    """POST /api/etl/harvest/ — called by cronjob.org at 12am."""
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed."}, status=405)
    err = _check_secret(request)
    if err:
        return err
    return _queue_task(harvest_and_extract_only, "harvest_and_extract_only")


@csrf_exempt
def trigger_embed(request):
    """POST /api/etl/embed/ — called by cronjob.org at 1am."""
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed."}, status=405)
    err = _check_secret(request)
    if err:
        return err
    return _queue_task(embed_pending_documents, "embed_pending_documents")


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health),
    path("api/etl/harvest/", trigger_harvest),
    path("api/etl/embed/", trigger_embed),
    path("api/", include("documents.urls")),
    path("api/", include("chat.urls")),
]