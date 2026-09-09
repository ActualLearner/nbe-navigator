"""sync_docs management command — the canonical ETL entry point (D7).

Replaces ``sync_nbe_docs``: selects sources with ``--source <slug>[,slug]``
or ``--all`` and pipeline stages with ``--stage harvest|embed|summarize|all``.
``--all`` harvests active sources concurrently (different domains, no shared
rate limit, D1); one source failing never blocks the others.

Every invocation writes a :class:`~documents.models.HarvestRun` per source so
scheduled runs are observable (PRD §12): started/finished timestamps,
per-stage counts, truncated error text, and the triggering mode.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

logger = logging.getLogger(__name__)

# Keep run records readable in the admin; a runaway connector must not fill
# the errors column with megabytes of text.
ERRORS_LIMIT = 4000


def _truncate_errors(text: str, limit: int = ERRORS_LIMIT) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    suffix = f"... ({len(text) - limit} more chars truncated)"
    return text[: limit - len(suffix)] + suffix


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
        parser.add_argument(
            "--trigger",
            choices=["scheduler", "manual", "cli"],
            default="cli",
            help="How this run was triggered (recorded on HarvestRun).",
        )

    def handle(self, *args, **options):
        from documents.connectors import active_connectors, get_connectors
        from documents.models import HarvestRun

        stage = options["stage"]
        trigger = options["trigger"]

        if options["all"]:
            connectors = active_connectors()
        elif options["source"]:
            slugs = [s.strip() for s in options["source"].split(",") if s.strip()]
            if not slugs:
                raise CommandError("--source requires at least one slug.")
            connectors = [
                connector for slug in slugs for connector in get_connectors(slug)
            ]
        else:
            raise CommandError("Provide --source <slug>[,slug] or --all.")

        # One run per source even when a source registers several connectors.
        runs: dict[str, HarvestRun] = {}
        for connector in connectors:
            if connector.slug not in runs:
                runs[connector.slug] = HarvestRun.objects.create(
                    source=connector.source, trigger=trigger
                )

        try:
            if stage in ("harvest", "all"):
                self._run_harvest(connectors, runs, concurrent=bool(options["all"]))
            if stage in ("embed", "all"):
                self._run_embed(runs)
            if stage in ("summarize", "all"):
                self._run_summarize(runs)
        finally:
            now = timezone.now()
            for run in runs.values():
                run.finished_at = now
                run.save(update_fields=["finished_at"])

        self.stdout.write("Done.")

    def _run_harvest(self, connectors, runs, *, concurrent: bool):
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
                    self._record(connector, runs[connector.slug], future.result())
            return

        for connector in connectors:
            self._record(connector, runs[connector.slug], self._harvest_one(connector))

    def _harvest_one(self, connector):
        """Run one connector's harvest; return (summary, error) — never raise.

        Returns ``(None, error_text)`` when the connector raised, so the
        caller can record the failure on the run record. Harvesting itself
        does touch the database; what must stay out of worker threads is
        writing ``HarvestRun`` rows / passing ORM objects across threads.
        """
        from documents.services.etl import harvest_source

        try:
            return harvest_source(connector), None
        except Exception as exc:
            logger.exception("Harvest failed for source %s", connector.slug)
            return None, str(exc)

    def _record(self, connector, run, result) -> None:
        summary, error = result
        if error is not None:
            run.failed += 1
            run.errors = _truncate_errors(f"{connector.slug}: {error}")
            run.save(update_fields=["failed", "errors"])
            self.stdout.write(f"  FAILED: {connector.slug} (see logs)")
            return

        # A source can register several connectors (#70); they share one
        # HarvestRun row keyed by slug, so accumulate instead of overwrite.
        run.discovered += summary.pdf_links_found
        run.new_documents += summary.documents_created
        run.extracted += summary.extracted
        run.failed += len(summary.errors)
        run.errors = _truncate_errors(
            "\n".join(part for part in [run.errors, *summary.errors] if part)
        )
        run.save(
            update_fields=[
                "discovered",
                "new_documents",
                "extracted",
                "failed",
                "errors",
            ]
        )
        self.stdout.write(
            f"  {connector.slug}: pages={summary.pages_visited} "
            f"created={summary.documents_created} "
            f"extracted={summary.extracted} "
            f"skipped={summary.duplicates_skipped} "
            f"non_english={summary.non_english} errors={len(summary.errors)}"
        )
        for err in summary.errors:
            logger.warning(err)

    def _run_embed(self, runs):
        from documents.services.etl import embed_pending_documents

        self.stdout.write("=== Stage 2: Embed ===")
        for slug, run in runs.items():
            embed_ok, embed_err = embed_pending_documents(source=run.source)
            run.embedded = embed_ok
            run.failed += embed_err
            run.save(update_fields=["embedded", "failed"])
            self.stdout.write(f"  {slug}: embedded={embed_ok} errors={embed_err}")

    def _run_summarize(self, runs):
        from documents.services.etl import summarize_pending_documents

        self.stdout.write("=== Stage 3: Summarize ===")
        for slug, run in runs.items():
            summary_ok, summary_err = summarize_pending_documents(source=run.source)
            run.summarized = summary_ok
            run.failed += summary_err
            run.save(update_fields=["summarized", "failed"])
            self.stdout.write(f"  {slug}: summaries={summary_ok} errors={summary_err}")
