"""sync_docs management command — the canonical ETL entry point (D7).

Replaces ``sync_nbe_docs``: selects sources with ``--source <slug>[,slug]``
or ``--all`` and pipeline stages with ``--stage harvest|embed|summarize|all``.
``--all`` harvests active sources concurrently (different domains, no shared
rate limit, D1); one source failing never blocks the others.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from django.core.management.base import BaseCommand, CommandError

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        "Run the document ETL pipeline: harvest, embed, summarize. "
        "Select sources with --source <slug>[,slug] or --all; select stages "
        "with --stage harvest|embed|summarize|all (default all)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--source",
            help="Comma-separated source slugs to sync (e.g. nbe,esx).",
        )
        parser.add_argument(
            "--all",
            action="store_true",
            help="Run all active sources' harvests concurrently.",
        )
        parser.add_argument(
            "--stage",
            choices=["harvest", "embed", "summarize", "all"],
            default="all",
            help="Pipeline stages to run (default: all).",
        )

    def handle(self, *args, **options):
        from documents.connectors import active_connectors, get_connector

        stage = options["stage"]

        if options["all"]:
            connectors = active_connectors()
        elif options["source"]:
            slugs = [s.strip() for s in options["source"].split(",") if s.strip()]
            if not slugs:
                raise CommandError("--source requires at least one slug.")
            connectors = [get_connector(slug) for slug in slugs]
        else:
            raise CommandError("Provide --source <slug>[,slug] or --all.")

        if stage in ("harvest", "all"):
            self._run_harvest(connectors, concurrent=bool(options["all"]))
        if stage in ("embed", "all"):
            self._run_embed()
        if stage in ("summarize", "all"):
            self._run_summarize()

        self.stdout.write("Done.")

    def _run_harvest(self, connectors, *, concurrent: bool):
        if not connectors:
            self.stdout.write("=== Stage 1: Harvest ===\n  no connectors to run")
            return

        label = f"{len(connectors)} source(s)"
        self.stdout.write(f"=== Stage 1: Harvest ({label}) ===")

        if concurrent and len(connectors) > 1:
            with ThreadPoolExecutor(max_workers=len(connectors)) as executor:
                futures = {
                    executor.submit(self._harvest_one, connector): connector
                    for connector in connectors
                }
                for future in as_completed(futures):
                    connector = futures[future]
                    self._report(connector, future.result())
            return

        for connector in connectors:
            self._report(connector, self._harvest_one(connector))

    def _harvest_one(self, connector):
        """Run one connector's harvest; never raise — failure is reported."""
        from documents.services.etl import harvest_source

        try:
            return harvest_source(connector)
        except Exception:
            logger.exception("Harvest failed for source %s", connector.slug)
            return None

    def _report(self, connector, summary) -> None:
        if summary is None:
            self.stdout.write(f"  FAILED: {connector.slug} (see logs)")
            return
        self.stdout.write(
            f"  {connector.slug}: pages={summary.pages_visited} "
            f"created={summary.documents_created} "
            f"skipped={summary.duplicates_skipped} errors={len(summary.errors)}"
        )
        for err in summary.errors:
            logger.warning(err)

    def _run_embed(self):
        from documents.services.etl import embed_pending_documents

        self.stdout.write("=== Stage 2: Embed ===")
        embed_ok, embed_err = embed_pending_documents()
        self.stdout.write(f"  embedded={embed_ok} errors={embed_err}")

    def _run_summarize(self):
        from documents.services.etl import summarize_pending_documents

        self.stdout.write("=== Stage 3: Summarize ===")
        summary_ok, summary_err = summarize_pending_documents()
        self.stdout.write(f"  summaries={summary_ok} errors={summary_err}")
