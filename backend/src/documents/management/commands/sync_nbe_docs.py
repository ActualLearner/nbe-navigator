"""sync_nbe_docs management command."""

from __future__ import annotations

import logging

from django.core.management.base import BaseCommand

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Run the NBE document ETL pipeline."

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
