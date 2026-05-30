import hmac
import logging

from django.contrib import admin
from django.conf import settings
from django.http import JsonResponse
from django.urls import path, include
from django.views.decorators.csrf import csrf_exempt

from documents.tasks import (
    embed_pending_documents,
    harvest_and_extract_all,
    harvest_and_extract_only,
    sync_nbe_docs_nightly,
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


@csrf_exempt
def trigger_sync(request):
    """
    POST /api/sync/
    Protected by X-Sync-Secret header.
    Returns 202 immediately and queues the full ETL Celery task.
    """
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed."}, status=405)

    expected = settings.SYNC_SECRET
    if not expected:
        return JsonResponse({"detail": "Sync not configured."}, status=503)

    provided = request.headers.get("X-Sync-Secret", "")
    if not hmac.compare_digest(provided, expected):
        return JsonResponse({"detail": "Forbidden."}, status=403)

    return _queue_task(sync_nbe_docs_nightly, "sync_nbe_docs_nightly")


@csrf_exempt
def trigger_extract(request):
    """
    POST /api/sync/extract/
    Compatibility alias for the harvest/extract Celery orchestration.
    """
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed."}, status=405)

    expected = settings.SYNC_SECRET
    if not expected:
        return JsonResponse({"detail": "Sync not configured."}, status=503)

    provided = request.headers.get("X-Sync-Secret", "")
    if not hmac.compare_digest(provided, expected):
        return JsonResponse({"detail": "Forbidden."}, status=403)

    return _queue_task(harvest_and_extract_only, "harvest_and_extract_only")


@csrf_exempt
def trigger_reembed(request):
    """
    POST /api/sync/reembed/
    Compatibility alias for the embed Celery task.
    """
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed."}, status=405)

    expected = settings.SYNC_SECRET
    if not expected:
        return JsonResponse({"detail": "Sync not configured."}, status=503)

    provided = request.headers.get("X-Sync-Secret", "")
    if not hmac.compare_digest(provided, expected):
        return JsonResponse({"detail": "Forbidden."}, status=403)

    return _queue_task(embed_pending_documents, "embed_pending_documents")


@csrf_exempt
def trigger_harvest(request):
    """POST /api/etl/harvest/"""
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed."}, status=405)

    expected = settings.SYNC_SECRET
    if not expected:
        return JsonResponse({"detail": "Sync not configured."}, status=503)

    provided = request.headers.get("X-Sync-Secret", "")
    if not hmac.compare_digest(provided, expected):
        return JsonResponse({"detail": "Forbidden."}, status=403)

    return _queue_task(harvest_and_extract_only, "harvest_and_extract_only")


@csrf_exempt
def trigger_embed(request):
    """POST /api/etl/embed/"""
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed."}, status=405)

    expected = settings.SYNC_SECRET
    if not expected:
        return JsonResponse({"detail": "Sync not configured."}, status=503)

    provided = request.headers.get("X-Sync-Secret", "")
    if not hmac.compare_digest(provided, expected):
        return JsonResponse({"detail": "Forbidden."}, status=403)

    return _queue_task(embed_pending_documents, "embed_pending_documents")


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health),
    path("api/sync/", trigger_sync),
    path("api/sync/extract/", trigger_extract),
    path("api/sync/reembed/", trigger_reembed),
    path("api/etl/harvest/", trigger_harvest),
    path("api/etl/embed/", trigger_embed),
    path("api/", include("documents.urls")),
    path("api/", include("chat.urls")),
]
