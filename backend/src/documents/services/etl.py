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


def embed_pending_documents() -> tuple[int, int, int]:
    """Embed harvested documents that have markdown but are not embedded.

    Returns:
        (embed_ok, embed_err, remaining) where *remaining* is the number of
        documents still pending after this run — non-zero when a quota limit
        interrupted the loop early.
    """
    embed_ok = embed_err = 0

    pending = list(
        Document.objects.filter(embedded=False)
        .exclude(extracted_markdown__isnull=True)
        .exclude(extracted_markdown="")
        .order_by("created_at")
    )
    total = len(pending)
    logger.info("embed_pending_documents: %d documents to embed", total)

    for idx, doc in enumerate(pending):
        markdown_text = doc.extracted_markdown or ""
        try:
            # embed_document() persists embedded=True on the document instance
            # via asave() before returning — no second update needed here.
            n = asyncio.run(embed_document(doc, markdown_text))
            logger.info(
                "Embedded %d chunks for %s (%d/%d)",
                n,
                doc.filename,
                idx + 1,
                total,
            )
            embed_ok += 1
        except DailyQuotaError:
            remaining = total - idx  # includes the doc that just failed
            logger.warning(
                "Daily quota exceeded after %d embedded — %d documents still pending.",
                embed_ok,
                remaining,
            )
            return embed_ok, embed_err, remaining
        except Exception:
            logger.exception("Error embedding %s", doc.filename)
            embed_err += 1

    remaining = (
        Document.objects.filter(embedded=False)
        .exclude(extracted_markdown__isnull=True)
        .exclude(extracted_markdown="")
        .count()
    )
    logger.info(
        "embed_pending_documents complete: ok=%d err=%d remaining=%d",
        embed_ok,
        embed_err,
        remaining,
    )
    return embed_ok, embed_err, remaining


def summarize_embedded_documents() -> tuple[int, int]:
    """Summarize embedded documents that still lack summaries."""
    from documents.services.summarizer import generate_summary

    summaries_created = summary_errors = 0

    pending = list(
        Document.objects.filter(embedded=True, summary__isnull=True).order_by(
            "created_at"
        )
    )

    for doc in pending:
        if not doc.extracted_markdown:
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
