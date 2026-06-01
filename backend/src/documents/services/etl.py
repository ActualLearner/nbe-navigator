"""ETL orchestrator — harvest, embed, summarize."""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import uuid

from django.utils import timezone as dj_timezone
from asgiref.sync import sync_to_async

from documents.models import Document
from documents.services.embedder import embed_document
from documents.services.extractor import extract_pdf_to_text
from documents.services.pdf_harvester import (
    PdfHarvestSummary,
    harvest_pdf_seed,
)
from documents.scraper_config import PdfSeed
from documents.services.errors import DailyQuotaError

logger = logging.getLogger(__name__)


def _delete_temp_pdf(pdf_path: Path) -> None:
    try:
        pdf_path.unlink()
    except FileNotFoundError:
        return
    except Exception:
        logger.warning("Failed to delete temp PDF %s", pdf_path, exc_info=True)


def _extract_markdown_from_temp_pdf(document: Document, pdf_path: Path) -> str:
    title = document.title or document.filename
    try:
        return extract_pdf_to_text(pdf_path, title=title)
    finally:
        _delete_temp_pdf(pdf_path)


def persist_extracted_markdown(document: Document, markdown_text: str) -> None:
    Document.objects.filter(pk=document.pk).update(extracted_markdown=markdown_text)


def harvest_and_extract_seed(seed: PdfSeed) -> PdfHarvestSummary:
    """Harvest one PDF seed and persist extracted markdown for new documents."""
    summary, pending = harvest_pdf_seed(seed)

    total_files = len(pending)
    for index, (document, pdf_path) in enumerate(pending, start=1):
        label = document.filename or document.title or seed.url
        try:
            logger.info("Extracting file %d/%d: %s", index, total_files, label)
            markdown_text = _extract_markdown_from_temp_pdf(document, pdf_path)
        except Exception:
            logger.exception("Error extracting %s", document.filename)
            summary.errors.append(f"{document.source_url}: extraction failed")
            continue

        persist_extracted_markdown(document, markdown_text)
        logger.info("Completed extraction for file %d/%d: %s", index, total_files, label)

    return summary


def claim_pending_embeddable_document(worker_id: str) -> Document | None:
    """Atomically claim a harvested document that still needs embedding."""
    candidate = (
        Document.objects.filter(embedded=False)
        .exclude(extracted_markdown__isnull=True)
        .exclude(extracted_markdown="")
        .filter(processing_by__isnull=True)
        .order_by("created_at")
        .first()
    )
    if not candidate:
        return None

    updated = (
        Document.objects.filter(pk=candidate.pk, processing_by__isnull=True)
        .update(processing_by=worker_id, processing_started_at=dj_timezone.now())
    )
    if updated:
        return Document.objects.get(pk=candidate.pk)
    return None


def release_claim_sync(doc: Document) -> None:
    Document.objects.filter(pk=doc.pk).update(processing_by=None, processing_started_at=None)


async def release_claim(doc: Document) -> None:
    await sync_to_async(Document.objects.filter(pk=doc.pk).update)(
        processing_by=None, processing_started_at=None
    )


async def mark_embedded(doc: Document) -> None:
    await sync_to_async(Document.objects.filter(pk=doc.pk).update)(
        embedded=True, processing_by=None, processing_started_at=None
    )


async def _embed_markdown(document: Document, markdown_text: str) -> tuple[int, int]:
    try:
        n = await embed_document(document, markdown_text)
        logger.info("Embedded %s chunks: %s", n, document.filename)
        await mark_embedded(document)
        return 1, 0
    except DailyQuotaError:
        logger.warning("Daily quota exceeded, stopping embed run.")
        await release_claim(document)
        return 0, 1
    except Exception:
        logger.exception("Error embedding %s", document.filename)
        await release_claim(document)
        return 0, 1


def embed_pending_documents() -> tuple[int, int]:
    """Embed all harvested documents that have extracted_markdown but are not yet embedded."""
    embed_ok = embed_err = 0

    while True:
        worker_id = str(uuid.uuid4())
        doc = claim_pending_embeddable_document(worker_id)
        if not doc:
            break

        markdown_text = doc.extracted_markdown or ""
        if not markdown_text.strip():
            logger.warning("Document %s has no extracted markdown; skipping", doc.source_url)
            release_claim_sync(doc)
            continue

        ok, err = asyncio.run(_embed_markdown(doc, markdown_text))
        embed_ok += ok
        embed_err += err

        # Stop early if we hit daily quota
        if err and ok == 0:
            break

    return embed_ok, embed_err


def summarize_embedded_documents() -> tuple[int, int]:
    """Summarize embedded documents that still lack summaries."""
    return asyncio.run(_summarize_pending())


async def _summarize_pending() -> tuple[int, int]:
    from documents.services.summarizer import generate_summary

    summaries_created = summary_errors = 0

    pending_docs = await sync_to_async(list)(
        Document.objects.filter(embedded=True, summary__isnull=True).order_by("created_at")
    )

    for doc in pending_docs:
        if not doc.extracted_markdown:
            continue
        try:
            summary = await generate_summary(doc.extracted_markdown)
            if summary:
                await sync_to_async(Document.objects.filter(pk=doc.pk).update)(summary=summary)
                logger.info("Generated summary for %s", doc.filename)
                summaries_created += 1
            else:
                summary_errors += 1
        except Exception:
            logger.exception("Error generating summary for %s", doc.filename)
            summary_errors += 1

    return summaries_created, summary_errors
