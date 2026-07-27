"""ETL orchestrator — harvest, embed, summarize."""

from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path

import requests
from documents.models import Document
from documents.scraper_config import PdfSeed
from documents.services.embedder import embed_document
from documents.services.errors import DailyQuotaError
from documents.services.extractor import extract_pdf_to_text
from documents.services.pdf_harvester import (
    INTER_REQUEST_DELAY,
    PdfHarvestSummary,
    build_requests_session,
    download_pdf_to_file,
    harvest_pdf_seed,
)
from documents.services.publication_date import parse_publication_date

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
    updates: dict[str, object] = {"extracted_markdown": markdown_text}
    publication_date = parse_publication_date(
        markdown_text, title=document.title or document.filename
    )
    if publication_date:
        updates["publication_date"] = publication_date
    Document.objects.filter(pk=document.pk).update(**updates)


def harvest_and_extract_seed(seed: PdfSeed) -> PdfHarvestSummary:
    """Harvest one PDF seed and persist extracted markdown for new documents."""
    summary, pending = harvest_pdf_seed(seed)
    http = build_requests_session()

    total_files = len(pending)
    for index, item in enumerate(pending, start=1):
        document = item.document
        label = document.filename or document.title or seed.url
        try:
            logger.info("Downloading file %d/%d: %s", index, total_files, label)
            time.sleep(INTER_REQUEST_DELAY)
            pdf_path = download_pdf_to_file(
                item.pdf.source_url,
                session=http,
                label=label,
                position=index,
                total=total_files,
            )
        except requests.RequestException as exc:
            logger.warning(
                "Failed to download PDF %s", item.pdf.source_url, exc_info=True
            )
            summary.errors.append(f"{item.pdf.source_url}: {exc}")
            continue
        except Exception:
            logger.exception("Failed to download PDF %s", item.pdf.source_url)
            summary.errors.append(f"{item.pdf.source_url}: download failed")
            continue

        try:
            logger.info("Extracting file %d/%d: %s", index, total_files, label)
            markdown_text = _extract_markdown_from_temp_pdf(document, pdf_path)
        except Exception:
            logger.exception("Error extracting %s", document.filename)
            summary.errors.append(f"{document.source_url}: extraction failed")
            continue

        persist_extracted_markdown(document, markdown_text)
        logger.info(
            "Completed extraction for file %d/%d: %s", index, total_files, label
        )

    return summary


def embed_pending_documents() -> tuple[int, int]:
    """Embed harvested documents that have markdown but are not embedded."""
    embed_ok = embed_err = 0

    # iterator(): each row carries the full extracted markdown, so loading the
    # whole backlog (300+ documents) into a list at once is real memory.
    pending = (
        Document.objects.filter(embedded=False)
        .exclude(extracted_markdown__isnull=True)
        .exclude(extracted_markdown="")
        .order_by("created_at")
        .iterator(chunk_size=10)
    )

    for doc in pending:
        markdown_text = doc.extracted_markdown or ""
        try:
            n = asyncio.run(embed_document(doc, markdown_text))
            logger.info("Embedded %s chunks: %s", n, doc.filename)
            Document.objects.filter(pk=doc.pk).update(embedded=True)
            embed_ok += 1
        except DailyQuotaError:
            logger.warning("Daily quota exceeded, stopping embed run.")
            break
        except Exception:
            logger.exception("Error embedding %s", doc.filename)
            embed_err += 1

    return embed_ok, embed_err


def summarize_pending_documents() -> tuple[int, int]:
    """Summarize documents with extracted markdown that still lack summaries.

    Deliberately independent of embedding status: the Gemini embed stage runs
    under a daily quota and can lag by weeks, and a summary only needs the
    markdown — gating on embedded=True starved the summary queue.
    """
    from documents.services.summarizer import CONTENT_THRESHOLD, generate_summary

    summaries_created = summary_errors = 0

    pending = (
        Document.objects.filter(summary__isnull=True)
        .exclude(extracted_markdown__isnull=True)
        .exclude(extracted_markdown="")
        .order_by("created_at")
        .iterator(chunk_size=10)
    )

    for doc in pending:
        if len(doc.extracted_markdown.strip()) < CONTENT_THRESHOLD:
            # Permanently too short to summarize. Store the empty string —
            # the API already treats "" as "no summary", and it takes the row
            # out of the summary__isnull=True queue instead of retrying it
            # (and paying an LLM call) every night forever.
            Document.objects.filter(pk=doc.pk).update(summary="")
            continue
        try:
            summary = asyncio.run(generate_summary(doc.extracted_markdown))
            if summary:
                Document.objects.filter(pk=doc.pk).update(summary=summary)
                logger.info("Generated summary for %s", doc.filename)
                summaries_created += 1
            else:
                summary_errors += 1
        except Exception:
            logger.exception("Error generating summary for %s", doc.filename)
            summary_errors += 1

    return summaries_created, summary_errors
