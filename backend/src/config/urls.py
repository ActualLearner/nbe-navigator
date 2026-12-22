import hmac
import logging
import os
import time

from django.conf import settings
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from django.views.decorators.cache import cache_control
from django.views.decorators.csrf import csrf_exempt

from documents.feeds import NewestDocumentsFeed
from documents.views import SourceListView

logger = logging.getLogger(__name__)


def health(request):
    """Shallow liveness probe by default; ``?deep=1`` also checks the DB.

    The shallow form stays dependency-free so load-balancer probes and
    Render's health check can't be failed by a transient DB blip; the deep
    form is for humans and uptime monitors that want to detect a wedged
    database connection.
    """
    if request.GET.get("deep"):
        from django.db import connection

        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception:
            logger.exception("Deep health check failed: database unreachable")
            return JsonResponse({"status": "error", "database": "down"}, status=503)
        return JsonResponse({"status": "ok", "database": "ok"})
    return JsonResponse({"status": "ok"})


def _check_secret(request):
    expected = settings.SYNC_SECRET
    if not expected:
        return JsonResponse({"detail": "Sync not configured."}, status=503)
    provided = request.headers.get("X-Sync-Secret", "")
    # Compare as bytes: compare_digest raises TypeError on non-ASCII str
    # input, which would turn a garbage header into a 500 instead of a 403.
    if not hmac.compare_digest(
        provided.encode("utf-8", "surrogateescape"), expected.encode("utf-8")
    ):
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
    from documents.connectors import active_connectors
    from documents.services.etl import harvest_source

    results = []
    for connector in active_connectors():
        try:
            summary = harvest_source(connector)
        except Exception:
            # Isolate source failures so one broken connector doesn't abort
            # the rest of the manual run.
            logger.exception("Harvest failed for source %s", connector.slug)
            results.append(
                {
                    "source": connector.slug,
                    "pages_visited": 0,
                    "documents_created": 0,
                    "errors": ["harvest failed — see server logs"],
                }
            )
            continue
        results.append(
            {
                "source": connector.slug,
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
        summarize_pending_documents,
    )

    embed_ok, embed_err = embed_pending_documents(deadline=time.monotonic() + 60)
    summary_ok, summary_err = summarize_pending_documents()
    return JsonResponse(
        {
            "status": "done",
            "embed_ok": embed_ok,
            "embed_err": embed_err,
            "summaries_created": summary_ok,
            "summary_errors": summary_err,
        }
    )


urlpatterns = [
    # Admin path is configurable so the default /admin/ probe target moves.
    path(os.environ.get("ADMIN_URL", "admin/"), admin.site.urls),
    path("api/health/", health),
    path("api/etl/harvest/", trigger_harvest),
    path("api/etl/embed/", trigger_embed),
    path("api/sources/", SourceListView.as_view(), name="source-list"),
    path("api/", include("users.urls")),
    path("api/documents/", include("documents.urls")),
    path("api/alerts/", include("alerts.urls")),
    path("api/", include("chat.urls")),
    # The site rewrites its /feed.xml to this one (frontend/vercel.json).
    path("feed.xml", cache_control(public=True, max_age=900)(NewestDocumentsFeed())),
]
