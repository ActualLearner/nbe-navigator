from django.contrib import admin
from django.urls import path, include
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
import hmac
import hashlib


def health(request):
    return JsonResponse({"status": "ok"})


@csrf_exempt
def trigger_sync(request):
    """
    POST /api/sync/
    Called by an external cron service (cron-job.org etc.).
    Protected by a secret token in the X-Sync-Secret header.
    """
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed."}, status=405)

    expected = settings.SYNC_SECRET
    if not expected:
        return JsonResponse({"detail": "Sync not configured."}, status=503)

    provided = request.headers.get("X-Sync-Secret", "")
    if not hmac.compare_digest(provided, expected):
        return JsonResponse({"detail": "Forbidden."}, status=403)

    try:
        from documents.services.pipeline import run_etl

        summary = run_etl()
        return JsonResponse(
            {
                "pages_visited": summary.pages_visited,
                "pdf_links_found": summary.pdf_links_found,
                "documents_created": summary.documents_created,
                "duplicates_skipped": summary.duplicates_skipped,
                "embed_ok": summary.embed_ok,
                "embed_err": summary.embed_err,
                "errors": summary.errors,
            }
        )
    except Exception as exc:
        return JsonResponse({"detail": str(exc)}, status=500)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health),
    path("api/sync/", trigger_sync),
    path("api/", include("chat.urls")),
]
