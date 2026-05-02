import hmac
import logging
import threading

from django.contrib import admin
from django.conf import settings
from django.http import JsonResponse
from django.urls import path, include
from django.views.decorators.csrf import csrf_exempt

logger = logging.getLogger(__name__)


def health(request):
    return JsonResponse({"status": "ok"})


def _run_etl_in_background():
    """
    Runs the full ETL pipeline in a plain background thread.

    Using a fresh thread (not the ASGI event loop thread) means:
    - asyncio.run() inside run_etl() gets a clean event loop with no conflicts
    - sync_to_async / asave() work correctly
    - The HTTP response returns immediately (202) without waiting for completion
    """
    try:
        from documents.services.pipeline import run_etl

        summary = run_etl()
        logger.info(
            "Background sync complete: %d embedded, %d errors",
            summary.embed_ok,
            summary.embed_err,
        )
    except Exception:
        logger.exception("Background sync failed")


@csrf_exempt
def trigger_sync(request):
    """
    POST /api/sync/
    Protected by X-Sync-Secret header.
    Returns 202 immediately and runs ETL in a background thread.
    """
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed."}, status=405)

    expected = settings.SYNC_SECRET
    if not expected:
        return JsonResponse({"detail": "Sync not configured."}, status=503)

    provided = request.headers.get("X-Sync-Secret", "")
    if not hmac.compare_digest(provided, expected):
        return JsonResponse({"detail": "Forbidden."}, status=403)

    thread = threading.Thread(target=_run_etl_in_background, daemon=True)
    thread.start()

    return JsonResponse({"status": "sync started"}, status=202)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health),
    path("api/sync/", trigger_sync),
    path("api/", include("chat.urls")),
]
