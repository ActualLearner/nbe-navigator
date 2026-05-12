"""
sync_nbe_docs — full in-memory ETL pipeline management command.

Each discovered PDF is processed end-to-end (download → extract → embed)
before moving to the next one.  If a run is interrupted, already-embedded
documents are skipped on the next run via the source_url + embedded=True check
in the harvester — no re-downloading, no re-embedding.

Usage:
    python manage.py sync_nbe_docs
    python manage.py sync_nbe_docs --skip-harvest   # re-embed non-embedded docs only
    python manage.py sync_nbe_docs --skip-embed     # harvest + register only, no embedding
"""

from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path
from urllib.parse import urlparse

from django.core.management.base import BaseCommand
from django.utils import timezone

from documents.services.etl_config import get_resume_after

from documents.models import Document
from documents.services.embedder import embed_document
from documents.services.extractor import extract_bytes_to_text
from documents.services.pdf_harvester import (
    PdfHarvestSummary,
    build_requests_session,
    discover_pdf_links,
    download_pdf_bytes,
    pdf_from_detail_page,
    register_document,
    INTER_REQUEST_DELAY,
)
from documents.scraper_config import PDF_HARVEST_SEEDS

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Full in-memory ETL: harvest NBE PDFs → extract → embed, one document at a time."

    def add_arguments(self, parser):
        parser.add_argument(
            "--skip-harvest",
            action="store_true",
            help="Skip scraping; re-download and embed any non-embedded documents.",
        )
        parser.add_argument(
            "--skip-embed",
            action="store_true",
            help="Register new documents but do not embed them.",
        )

    def handle(self, *args, **options):
        skip_harvest = options["skip_harvest"]
        skip_embed = options["skip_embed"]

        # Delegate orchestration to the deep ETL module
        from documents.services import etl

        if skip_harvest:
            embed_ok, embed_err = etl.reembed_pending(skip_embed)
            logger.info("Re-embed done: %s embedded, %s errors", embed_ok, embed_err)
        else:
            summary = etl.run_harvest_and_process(skip_embed=skip_embed)
            logger.info(
                "Done: %s pages visited, %s links found, %s new, %s already embedded, %s embedded this run, %s embed errors",
                summary.pages_visited,
                summary.pdf_links_found,
                summary.documents_created,
                summary.duplicates_skipped,
                summary.embed_ok,
                summary.embed_err,
            )
            for err in summary.errors:
                logger.warning("%s", err)

    # ── Harvest path ──────────────────────────────────────────────────────────

    def _harvest_and_process(self, skip_embed: bool) -> None:
        session = build_requests_session()
        total = PdfHarvestSummary()
        embed_ok = embed_err = 0

        for seed in PDF_HARVEST_SEEDS:
            logger.info("Harvesting: %s (%s)", seed.category, seed.url)
            try:
                response = session.get(seed.url, timeout=30)
                response.raise_for_status()
            except Exception:
                logger.warning("Could not fetch seed %s", seed.url, exc_info=True)
                total.errors.append(f"{seed.url}: request failed")
                continue

            total.pages_visited += 1
            direct_pdfs, detail_pages = discover_pdf_links(
                response.text, seed.url, seed.category
            )

            for detail_url, link_text in detail_pages:
                total.pages_visited += 1
                pdf = pdf_from_detail_page(
                    detail_url, link_text, seed.category, session=session
                )
                if pdf:
                    direct_pdfs.append(pdf)
                else:
                    logger.warning("No PDF found on detail page %s", detail_url)
                    total.errors.append(f"{detail_url}: no PDF found on detail page")

            total.pdf_links_found += len(direct_pdfs)

            for pdf in direct_pdfs:
                document, created = register_document(pdf)

                if not created and document.embedded:
                    total.duplicates_skipped += 1
                    continue

                if created:
                    total.documents_created += 1

                if skip_embed:
                    continue

                # Download → extract → embed in one go
                try:
                    time.sleep(INTER_REQUEST_DELAY)
                    pdf_bytes = download_pdf_bytes(pdf.source_url, session=session)
                except Exception:
                    logger.warning(
                        "Download failed for %s", pdf.source_url, exc_info=True
                    )
                    total.errors.append(f"{pdf.source_url}: download failed")
                    continue

                ok, err = asyncio.run(_process_one(document, pdf_bytes))
                embed_ok += ok
                embed_err += err

        logger.info(
            "Done: %s pages visited, %s links found, %s new, %s already embedded, %s embedded this run, %s embed errors",
            total.pages_visited,
            total.pdf_links_found,
            total.documents_created,
            total.duplicates_skipped,
            embed_ok,
            embed_err,
        )
        for err in total.errors:
            logger.warning("%s", err)

    # ── Re-embed path (--skip-harvest) ────────────────────────────────────────

    def _reembed_pending(self, skip_embed: bool) -> None:
        not_embedded = list(
            Document.objects.filter(embedded=False).order_by("created_at")
        )
        if not not_embedded:
            logger.info("No non-embedded documents found.")
            return

        logger.info("Re-processing %s non-embedded document(s)", len(not_embedded))
        session = build_requests_session()
        embed_ok = embed_err = 0

        for document in not_embedded:
            try:
                time.sleep(INTER_REQUEST_DELAY)
                pdf_bytes = download_pdf_bytes(document.source_url, session=session)
            except Exception as exc:
                logger.warning(
                    "Download failed for %s", document.source_url, exc_info=True
                )
                continue

            if skip_embed:
                continue

            ok, err = asyncio.run(_process_one(document, pdf_bytes))
            embed_ok += ok
            embed_err += err

        logger.info("Done: %s embedded, %s errors", embed_ok, embed_err)


# ── Shared per-document pipeline ──────────────────────────────────────────────


async def _process_one(
    document: Document, pdf_bytes: bytes
) -> tuple[int, int]:
    """Download → extract → embed a single document. Returns (ok, err) counts."""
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
