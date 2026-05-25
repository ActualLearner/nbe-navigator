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
    - asyncio.run() inside the ETL orchestrator gets a clean event loop with no conflicts
    - sync_to_async / asave() work correctly
    - The HTTP response returns immediately (202) without waiting for completion
    """
    try:
        from documents.services import etl

        summary = etl.run_harvest_and_process()
        logger.info(
            "Background sync complete: %d embedded, %d errors",
            summary.embed_ok,
            summary.embed_err,
        )
    except Exception:
        logger.exception("Background sync failed")


def _run_extract_in_background():
    """
    Runs only the harvest -> download -> extract stage (no embedding).
    This persists `extracted_markdown` on created documents so embedding
    can be performed later.
    """
    try:
        from documents.services import etl

        summary = etl.run_harvest_and_process(skip_embed=True)
        logger.info(
            "Background extract complete: %d pages visited, %d docs created",
            summary.pages_visited,
            summary.documents_created,
        )
    except Exception:
        logger.exception("Background extract failed")


def _run_reembed_in_background():
    """Runs the re-embed flow (re-embed / embed pending documents)."""
    try:
        from documents.services import etl

        ok, err = etl.reembed_pending()
        logger.info("Re-embed complete: %d ok, %d err", ok, err)
    except Exception:
        logger.exception("Background re-embed failed")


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


@csrf_exempt
def trigger_extract(request):
    """
    POST /api/sync/extract/
    Runs harvest -> download -> extract only (no embedding). Protected by X-Sync-Secret.
    Returns 202 and runs in background.
    """
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed."}, status=405)

    expected = settings.SYNC_SECRET
    if not expected:
        return JsonResponse({"detail": "Sync not configured."}, status=503)

    provided = request.headers.get("X-Sync-Secret", "")
    if not hmac.compare_digest(provided, expected):
        return JsonResponse({"detail": "Forbidden."}, status=403)

    thread = threading.Thread(target=_run_extract_in_background, daemon=True)
    thread.start()

    return JsonResponse({"status": "extract started"}, status=202)


@csrf_exempt
def trigger_reembed(request):
    """
    POST /api/sync/reembed/
    Runs the re-embed worker which downloads (if needed) and chunks+embeds
    any pending documents. Protected by X-Sync-Secret.
    Returns 202 and runs in background.
    """
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed."}, status=405)

    expected = settings.SYNC_SECRET
    if not expected:
        return JsonResponse({"detail": "Sync not configured."}, status=503)

    provided = request.headers.get("X-Sync-Secret", "")
    if not hmac.compare_digest(provided, expected):
        return JsonResponse({"detail": "Forbidden."}, status=403)

    thread = threading.Thread(target=_run_reembed_in_background, daemon=True)
    thread.start()

    return JsonResponse({"status": "reembed started"}, status=202)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health),
    path("api/sync/", trigger_sync),
    path("api/sync/extract/", trigger_extract),
    path("api/sync/reembed/", trigger_reembed),
    path("api/", include("documents.urls")),
    path("api/", include("chat.urls")),
]
