"""Celery tasks for the NBE ETL pipeline."""

from __future__ import annotations

import logging

from celery import group, shared_task

from documents.scraper_config import PDF_HARVEST_SEEDS, PdfSeed
from documents.services import etl as etl_service

logger = logging.getLogger(__name__)


def _summary_payload(summary) -> dict:
    return {
        "pages_visited": summary.pages_visited,
        "pdf_links_found": summary.pdf_links_found,
        "documents_created": summary.documents_created,
        "duplicates_skipped": summary.duplicates_skipped,
        "errors": summary.errors,
    }


@shared_task(name="documents.harvest_seed")
def harvest_seed(seed_category: str, seed_url: str) -> dict:
    """Harvest and extract a single PDF seed. Runs in parallel across workers."""
    seed = PdfSeed(category=seed_category, url=seed_url)
    logger.info("Harvesting seed %s (%s)", seed.category, seed.url)
    summary = etl_service.harvest_and_extract_seed(seed)
    return _summary_payload(summary)


@shared_task(name="documents.harvest_and_extract_only")
def harvest_and_extract_only() -> dict:
    """Kick off parallel harvest/extract for all seeds. No embedding."""
    logger.info("Queueing extract-only harvest for %d seeds", len(PDF_HARVEST_SEEDS))
    async_result = group(
        harvest_seed.s(seed.category, seed.url) for seed in PDF_HARVEST_SEEDS
    )()
    return {
        "status": "queued",
        "task": "harvest_and_extract_only",
        "group_id": async_result.id,
    }


@shared_task(name="documents.embed_pending_documents")
def embed_pending_documents(seed_results: list[dict] | None = None) -> dict:
    """Embed all harvested documents that have extracted_markdown but aren't embedded yet."""
    logger.info("Embedding harvested documents")
    embed_ok, embed_err = etl_service.embed_pending_documents()
    summarize_task = summarize_embedded_documents.delay()
    result = {
        "embed_ok": embed_ok,
        "embed_err": embed_err,
        "summarize_task_id": summarize_task.id,
    }
    logger.info("Embed task complete: %s", result)
    return result


@shared_task(name="documents.summarize_embedded_documents")
def summarize_embedded_documents() -> dict:
    """Summarize documents that have been embedded but have no summary yet."""
    summary_ok, summary_err = etl_service.summarize_embedded_documents()
    result = {
        "summaries_created": summary_ok,
        "summary_errors": summary_err,
    }
    logger.info("Summary task complete: %s", result)
    return result