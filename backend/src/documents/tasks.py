import logging

try:
    from celery import shared_task
except ImportError:

    def shared_task(*_args, **_kwargs):
        def decorator(func):
            return func

        return decorator


from documents.services.pipeline import PipelineSummary, run_etl

logger = logging.getLogger(__name__)


@shared_task(name="documents.sync_nbe_docs_nightly")
def sync_nbe_docs_nightly() -> dict[str, int | list[str]]:
    """
    Celery Beat task: nightly full ETL — harvest → extract → embed.

    Replaces the old harvest-only task. Already-embedded documents are
    skipped via the source_url + embedded=True check in the pipeline, so
    re-running is always safe.
    """
    logger.info("Starting nightly NBE document sync...")
    summary: PipelineSummary = run_etl()
    result = {
        "pages_visited": summary.pages_visited,
        "pdf_links_found": summary.pdf_links_found,
        "documents_created": summary.documents_created,
        "duplicates_skipped": summary.duplicates_skipped,
        "embed_ok": summary.embed_ok,
        "embed_err": summary.embed_err,
        "errors": summary.errors,
    }
    logger.info("Nightly sync complete: %s", result)
    return result
