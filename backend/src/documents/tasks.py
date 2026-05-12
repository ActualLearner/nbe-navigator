"""
documents/tasks.py

Background sync helpers for the NBE ETL worker.

The sync task can be triggered via POST /api/sync/ (see config/urls.py)
or manually with:

    python src/manage.py sync_nbe_docs

"""

import logging

from documents.services import etl

logger = logging.getLogger(__name__)


def sync_nbe_docs_nightly() -> dict:
    """
    Full ETL — harvest → extract → embed → summarize.
    Already-embedded documents are skipped (source_url + embedded=True),
    so re-running is always safe.
    """
    logger.info("Starting NBE document sync...")
    summary = etl.run_harvest_and_process()
    result = {
        "pages_visited": summary.pages_visited,
        "pdf_links_found": summary.pdf_links_found,
        "documents_created": summary.documents_created,
        "duplicates_skipped": summary.duplicates_skipped,
        "embed_ok": summary.embed_ok,
        "embed_err": summary.embed_err,
        "errors": summary.errors,
    }
    logger.info("Sync complete: %s", result)
    return result
