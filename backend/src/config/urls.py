import hmac
import logging
import threading

from django.conf import settings
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from django.views.decorators.csrf import csrf_exempt

logger = logging.getLogger(__name__)

# Prevents two concurrent HTTP-triggered embed runs from double-processing the
# same pending documents. GitHub-scheduled runs are serialised at the workflow
# level via the `concurrency:` group in embed-backfill.yml.
_embed_lock = threading.Lock()


def health(request):
    return JsonResponse({"status": "ok"})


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
    """POST /api/etl/harvest/ — runs harvest and extract synchronously."""
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed."}, status=405)
    err = _check_secret(request)
    if err:
        return err
    from documents.scraper_config import PDF_HARVEST_SEEDS
    from documents.services.etl import harvest_and_extract_seed

    results = []
    for seed in PDF_HARVEST_SEEDS:
        summary = harvest_and_extract_seed(seed)
        results.append(
            {
                "category": seed.category,
                "pages_visited": summary.pages_visited,
                "documents_created": summary.documents_created,
                "errors": summary.errors,
            }
        )
    return JsonResponse({"status": "done", "results": results})


@csrf_exempt
def trigger_embed(request):
    """POST /api/etl/embed/ — runs embed and summarize synchronously."""
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed."}, status=405)
    err = _check_secret(request)
    if err:
        return err
    from documents.services.etl import (
        embed_pending_documents,
        summarize_embedded_documents,
    )

    if not _embed_lock.acquire(blocking=False):
        return JsonResponse(
            {"status": "busy", "detail": "An embed run is already in progress."},
            status=409,
        )
    try:
        embed_ok, embed_err, remaining = embed_pending_documents()
        summary_ok, summary_err = summarize_embedded_documents()
    finally:
        _embed_lock.release()

    return JsonResponse(
        {
            "status": "done",
            "embed_ok": embed_ok,
            "embed_err": embed_err,
            "embed_remaining": remaining,
            "summaries_created": summary_ok,
            "summary_errors": summary_err,
        }
    )


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health),
    path("api/etl/harvest/", trigger_harvest),
    path("api/etl/embed/", trigger_embed),
    path("api/", include("users.urls")),
    path("api/documents/", include("documents.urls")),
    path(
        "api/", include("documents.urls")
    ),  # Backwards-compatible legacy document index.
    path("api/", include("chat.urls")),
]
