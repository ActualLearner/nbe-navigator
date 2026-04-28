"""
ETL pipeline orchestration.

Single source of truth for the harvest → extract → embed flow.
Called by both the `sync_nbe_docs` management command and the nightly Celery task.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from documents.scraper_config import PDF_HARVEST_SEEDS, PdfSeed
from documents.services.embedder import embed_document
from documents.services.extractor import extract_bytes_to_text
from documents.services.pdf_harvester import (
    INTER_REQUEST_DELAY,
    PdfHarvestSummary,
    build_requests_session,
    discover_pdf_links,
    download_pdf_bytes,
    pdf_from_detail_page,
    register_document,
)

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class PipelineSummary:
    pages_visited: int = 0
    pdf_links_found: int = 0
    documents_created: int = 0
    duplicates_skipped: int = 0
    embed_ok: int = 0
    embed_err: int = 0
    errors: list[str] = field(default_factory=list)


async def _process_one(document, pdf_bytes: bytes) -> tuple[int, int]:
    """Extract + embed a single document. Returns (ok, err)."""
    title = document.title or Path(urlparse(document.source_url).path).stem
    try:
        markdown_text = extract_bytes_to_text(pdf_bytes, title=title)
    except Exception as exc:
        logger.error("Error extracting %s", document.filename, exc_info=True)
        return 0, 1

    try:
        n = await embed_document(document, markdown_text)
        logger.info("Embedded %s chunks: %s", n, document.filename)
        return 1, 0
    except Exception as exc:
        logger.error("Error embedding %s", document.filename, exc_info=True)
        return 0, 1


def run_etl(
    *,
    seeds: tuple[PdfSeed, ...] = PDF_HARVEST_SEEDS,
    skip_embed: bool = False,
) -> PipelineSummary:
    """
    Full synchronous ETL: harvest → extract → embed, one document at a time.
    Safe to call from both management commands and Celery tasks.
    """
    session = build_requests_session()
    summary = PipelineSummary()

    for seed in seeds:
        logger.info("Harvesting seed %s (%s)", seed.category, seed.url)
        try:
            response = session.get(seed.url, timeout=30)
            response.raise_for_status()
        except Exception as exc:
            logger.warning("Could not fetch seed %s", seed.url, exc_info=True)
            summary.errors.append(f"{seed.url}: {exc}")
            continue

        summary.pages_visited += 1
        direct_pdfs, detail_pages = discover_pdf_links(
            response.text, seed.url, seed.category
        )

        for detail_url, link_text in detail_pages:
            summary.pages_visited += 1
            pdf = pdf_from_detail_page(
                detail_url, link_text, seed.category, session=session
            )
            if pdf:
                direct_pdfs.append(pdf)
            else:
                logger.warning("No PDF found on detail page %s", detail_url)
                summary.errors.append(f"{detail_url}: no PDF found on detail page")

        summary.pdf_links_found += len(direct_pdfs)

        for pdf in direct_pdfs:
            document, created = register_document(pdf)

            if not created and document.embedded:
                summary.duplicates_skipped += 1
                continue

            if created:
                summary.documents_created += 1

            if skip_embed:
                continue

            try:
                time.sleep(INTER_REQUEST_DELAY)
                pdf_bytes = download_pdf_bytes(pdf.source_url, session=session)
            except Exception as exc:
                logger.warning("Download failed for %s", pdf.source_url, exc_info=True)
                summary.errors.append(f"{pdf.source_url}: download failed: {exc}")
                continue

            ok, err = asyncio.run(_process_one(document, pdf_bytes))
            summary.embed_ok += ok
            summary.embed_err += err

    return summary
