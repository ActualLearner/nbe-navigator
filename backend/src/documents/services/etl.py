"""ETL orchestrator module — deepened ETL orchestrator seam.

Expose a small interface for running harvest+process and re-embed flows,
claiming pending docs, and setting resume_after. Centralizes resume checks
and simple claim semantics so callers remain small.
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import time
import uuid

from django.utils import timezone as dj_timezone
from asgiref.sync import sync_to_async

from documents.models import Document
from documents.services.embedder import embed_document
from documents.services.extractor import extract_pdf_to_text
from documents.services.pdf_harvester import (
    PdfHarvestSummary,
    build_requests_session,
    discover_pdf_links,
    download_pdf_to_file,
    harvest_pdf_seed,
    pdf_from_detail_page,
    register_document,
    INTER_REQUEST_DELAY,
)
from documents.scraper_config import PDF_HARVEST_SEEDS, PdfSeed
from documents.services.etl_config import get_resume_after, set_resume_after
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
        logger.debug(
            "Persisted markdown for %s (%d chars)",
            document.filename,
            len(markdown_text),
        )
        logger.info("Completed extraction for file %d/%d: %s", index, total_files, label)

    return summary


def claim_pending_document(worker_id: str) -> Document | None:
    """Atomically claim a pending document for processing.

    Returns the claimed `Document` or None if none available.
    """
    resume_after = get_resume_after()
    if resume_after and dj_timezone.now() < resume_after:
        return None

    # Simple optimistic claim: find candidate, then attempt conditional update.
    candidate = (
        Document.objects.filter(embedded=False)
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
    # somebody else claimed it
    return None


def claim_pending_embeddable_document(worker_id: str) -> Document | None:
    """Atomically claim a harvested document that still needs embedding."""
    resume_after = get_resume_after()
    if resume_after and dj_timezone.now() < resume_after:
        return None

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


async def release_claim(doc: Document) -> None:
    """Release a previously claimed document (async-friendly)."""
    await sync_to_async(Document.objects.filter(pk=doc.pk).update)(
        processing_by=None, processing_started_at=None
    )


def release_claim_sync(doc: Document) -> None:
    """Synchronous release helper for callers that run in sync context."""
    Document.objects.filter(pk=doc.pk).update(processing_by=None, processing_started_at=None)


async def mark_embedded(doc: Document) -> None:
    """Mark a document embedded and clear processing metadata (async-friendly)."""
    await sync_to_async(Document.objects.filter(pk=doc.pk).update)(
        embedded=True, processing_by=None, processing_started_at=None
    )


async def _embed_markdown(document: Document, markdown_text: str) -> tuple[int, int]:
    """Embed extracted markdown and clear claim metadata."""
    try:
        n = await embed_document(document, markdown_text)
        logger.info("Embedded %s chunks: %s", n, document.filename)
        await mark_embedded(document)
        return 1, 0
    except DailyQuotaError:
        tomorrow = (dj_timezone.now() + dj_timezone.timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        await sync_to_async(set_resume_after)(tomorrow)
        await release_claim(document)
        return 0, 1
    except Exception:
        logger.exception("Error embedding %s", document.filename)
        await release_claim(document)
        return 0, 1


def embed_pending_documents() -> tuple[int, int]:
    """Embed harvested documents that already have extracted markdown."""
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

    return embed_ok, embed_err


def summarize_embedded_documents() -> tuple[int, int]:
    """Summarize embedded documents that still lack summaries."""
    return asyncio.run(_summarize_pending())


def run_harvest_and_process(seeds: tuple = PDF_HARVEST_SEEDS, skip_embed: bool = False) -> PdfHarvestSummary:
    """Harvest configured seeds and process documents end-to-end.

    This centralizes the harvest→extract→embed orchestration and respects
    `resume_after` on startup.
    """
    resume_after = get_resume_after()
    if resume_after and dj_timezone.now() < resume_after:
        logger.info("ETL paused until %s, exiting.", resume_after)
        return PdfHarvestSummary()

    session = build_requests_session()
    total = PdfHarvestSummary()

    for seed in seeds:
        logger.info("Harvesting: %s (%s)", seed.category, seed.url)
        try:
            response = session.get(seed.url, timeout=30)
            response.raise_for_status()
        except Exception:
            logger.warning("Could not fetch seed %s", seed.url, exc_info=True)
            total.errors.append(f"{seed.url}: request failed")
            continue

        total.pages_visited += 1
        direct_pdfs, detail_pages = discover_pdf_links(response.text, seed.url, seed.category)

        for detail_url, link_text in detail_pages:
            total.pages_visited += 1
            pdf = pdf_from_detail_page(detail_url, link_text, seed.category, session=session)
            if pdf:
                direct_pdfs.append(pdf)
            else:
                logger.warning("No PDF found on detail page %s", detail_url)
                total.errors.append(f"{detail_url}: no PDF found on detail page")

        total.pdf_links_found += len(direct_pdfs)
        total_files = len(direct_pdfs)

        for index, pdf in enumerate(direct_pdfs, start=1):
            document, created = register_document(pdf)
            label = document.filename or document.title or pdf.source_url
            logger.info("File %d/%d: %s (%s)", index, total_files, label, pdf.source_url)

            if not created and document.embedded:
                total.duplicates_skipped += 1
                logger.info("Skipping already embedded file %d/%d: %s", index, total_files, label)
                continue

            if created:
                total.documents_created += 1

            try:
                time.sleep(INTER_REQUEST_DELAY)
                pdf_path = download_pdf_to_file(
                    pdf.source_url,
                    session=session,
                    label=label,
                    position=index,
                    total=total_files,
                )
            except Exception as exc:
                logger.warning("Download failed for %s", pdf.source_url, exc_info=True)
                total.errors.append(f"{pdf.source_url}: download failed: {exc}")
                continue

            if skip_embed:
                try:
                    logger.info("Extracting file %d/%d: %s", index, total_files, label)
                    markdown_text = _extract_markdown_from_temp_pdf(document, pdf_path)
                except Exception:
                    logger.exception("Error extracting %s", document.filename)
                    total.errors.append(f"{pdf.source_url}: extraction failed")
                    continue

                persist_extracted_markdown(document, markdown_text)
                logger.debug(
                    "Persisted markdown for %s (%d chars)",
                    document.filename,
                    len(markdown_text),
                )
                logger.info("Completed extraction for file %d/%d: %s", index, total_files, label)
                continue

            logger.info("Extracting file %d/%d: %s", index, total_files, label)
            ok, err = asyncio.run(_process_one(document, pdf_path))
            total.embed_ok += ok
            total.embed_err += err

    if not skip_embed:
        # Stage 2: summarize any newly-embedded documents
        try:
            summary_ok, summary_err = asyncio.run(_summarize_pending())
            logger.info("Summary stage done: %s summaries, %s errors", summary_ok, summary_err)
        except Exception:
            logger.exception("Summary stage failed")

    return total


def reembed_pending(skip_embed: bool = False) -> tuple[int, int]:
    """Re-embed all non-embedded documents (claiming each atomically).

    Returns (embedded_ok, embed_err).
    """
    embed_ok = embed_err = 0

    while True:
        worker_id = str(uuid.uuid4())
        doc = claim_pending_document(worker_id)
        if not doc:
            break

        logger.info("Processing claimed document %s", doc.source_url)
        try:
            time.sleep(INTER_REQUEST_DELAY)
            pdf_path = download_pdf_to_file(
                doc.source_url,
                session=build_requests_session(),
                label=doc.filename or doc.title or doc.source_url,
            )
        except Exception:
            logger.warning("Download failed for %s", doc.source_url, exc_info=True)
            release_claim_sync(doc)
            continue

        if skip_embed:
            _delete_temp_pdf(pdf_path)
            release_claim_sync(doc)
            continue

        ok, err = asyncio.run(_process_one(doc, pdf_path))
        if ok:
            embed_ok += ok
        if err:
            embed_err += err

    return embed_ok, embed_err


async def _process_one(document: Document, pdf_path: Path) -> tuple[int, int]:
    """Extract + embed a single document. Returns (ok, err)."""
    try:
        markdown_text = _extract_markdown_from_temp_pdf(document, pdf_path)
    except Exception:
        logger.exception("Error extracting %s", document.filename)
        await release_claim(document)
        return 0, 1

    # Persist extracted markdown (durable artifact for retry and audit)
    await sync_to_async(persist_extracted_markdown)(document, markdown_text)
    logger.debug(
        "Persisted markdown for %s (%d chars)", document.filename, len(markdown_text)
    )

    return await _embed_markdown(document, markdown_text)


async def _summarize_pending() -> tuple[int, int]:
    """Stage 2: Summarize all embedded documents that don't have a summary yet.

    Returns (summaries_created, summary_errors).
    Non-blocking: failures are logged but don't stop the run.
    """
    from documents.services.summarizer import generate_summary

    summaries_created = summary_errors = 0

    # Find all embedded documents needing summaries.
    pending_docs = await sync_to_async(list)(
        Document.objects.filter(embedded=True, summary__isnull=True).order_by(
            "created_at"
        )
    )

    for doc in pending_docs:
        if not doc.extracted_markdown:
            logger.warning(
                "Document %s is embedded but has no extracted_markdown; skipping summary",
                doc.source_url,
            )
            continue

        try:
            summary = await generate_summary(doc.extracted_markdown)
            if summary:
                await sync_to_async(Document.objects.filter(pk=doc.pk).update)(
                    summary=summary
                )
                logger.info("Generated summary for %s", doc.filename)
                summaries_created += 1
            else:
                logger.warning(
                    "generate_summary returned None for %s after retries",
                    doc.filename,
                )
                summary_errors += 1
        except Exception:
            logger.exception("Error generating summary for %s", doc.filename)
            summary_errors += 1

    return summaries_created, summary_errors
