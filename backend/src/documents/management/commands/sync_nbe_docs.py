"""sync_nbe_docs management command — called by GitHub Actions nightly ETL."""

from __future__ import annotations

import logging

from django.core.management.base import BaseCommand

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        "Run the NBE document ETL pipeline: harvest all seeds, "
        "then embed and summarize."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--skip-harvest",
            action="store_true",
            help="Skip harvesting; only embed and summarize pending documents.",
        )
        parser.add_argument(
            "--skip-embed",
            action="store_true",
            help="Only harvest and extract; do not embed or summarize.",
        )

    def handle(self, *args, **options):
        from documents.scraper_config import PDF_HARVEST_SEEDS
        from documents.services.etl import (
            embed_pending_documents,
            harvest_and_extract_seed,
            summarize_embedded_documents,
        )

        if not options["skip_harvest"]:
            self.stdout.write("=== Stage 1: Harvest ===")
            for seed in PDF_HARVEST_SEEDS:
                self.stdout.write(f"Harvesting: {seed.category}")
                summary = harvest_and_extract_seed(seed)
                self.stdout.write(
                    f"  pages={summary.pages_visited} "
                    f"created={summary.documents_created} "
                    f"skipped={summary.duplicates_skipped} errors={len(summary.errors)}"
                )
                for err in summary.errors:
                    logger.warning(err)

        if not options["skip_embed"]:
            self.stdout.write("=== Stage 2: Embed ===")
            embed_ok, embed_err, remaining = embed_pending_documents()
            self.stdout.write(
                f"  embedded={embed_ok} errors={embed_err} remaining={remaining}"
            )

            self.stdout.write("=== Stage 3: Summarize ===")
            summary_ok, summary_err = summarize_embedded_documents()
            self.stdout.write(f"  summaries={summary_ok} errors={summary_err}")

        self.stdout.write("Done.")
