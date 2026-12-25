"""sync_docs management command — the canonical ETL entry point (D7).

Replaces ``sync_nbe_docs``: selects sources with ``--source <slug>[,slug]``
or ``--all`` and pipeline stages with ``--stage harvest|ocr|embed|summarize|all``.
``--all`` harvests active sources concurrently (different domains, no shared
rate limit, D1); one source failing never blocks the others.

Every invocation writes a :class:`~documents.models.HarvestRun` per source so
scheduled runs are observable (PRD §12): started/finished timestamps,
per-stage counts, truncated error text, and the triggering mode.
"""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import nullcontext
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from config.sentry import scheduled_sync

logger = logging.getLogger(__name__)

# --mode auto runs a full sync when a source has had none for this long,
# otherwise a quick one. The hourly scheduler thus does one full pass a day.
FULL_SYNC_INTERVAL = timedelta(hours=24)

# Keep run records readable in the admin; a runaway connector must not fill
# the errors column with megabytes of text.
ERRORS_LIMIT = 4000

# Scheduler interval minus room for summarize/alerts/housekeeping.
EMBED_STAGE_LATEST_START_OFFSET = 45 * 60


def _truncate_errors(text: str, limit: int = ERRORS_LIMIT) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    suffix = f"... ({len(text) - limit} more chars truncated)"
    return text[: limit - len(suffix)] + suffix


class Command(BaseCommand):
    help = (
        "Run the document ETL pipeline: harvest, read scans, embed, summarize, "
        "send alerts. "
        "Select sources with --source <slug>[,slug] or --all; select stages "
        "with --stage harvest|ocr|titles|embed|summarize|alerts|all (default all)."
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
            choices=[
                "harvest",
                "ocr",
                "titles",
                "embed",
                "summarize",
                "alerts",
                "housekeeping",
                "all",
            ],
            default="all",
            help="Pipeline stages to run (default: all).",
        )
        parser.add_argument(
            "--mode",
            choices=["quick", "full", "auto"],
            default=None,
            help=(
                "quick: stop at known documents; full: walk every listing; "
                "auto: full if the source had no full sync in 24h. Default: "
                "auto for --trigger scheduler, otherwise full."
            ),
        )
        parser.add_argument(
            "--trigger",
            choices=["scheduler", "manual", "cli"],
            default="cli",
            help="How this run was triggered (recorded on HarvestRun).",
        )

        parser.add_argument(
            "--document",
            type=int,
            action="append",
            metavar="ID",
            help="With --stage embed: make only this document searchable now. Repeatable.",
        )

    def handle(self, *args, **options):
        if options["document"] and options["stage"] != "embed":
            raise CommandError("--document needs --stage embed.")
        scheduled = options["trigger"] == "scheduler"
        with scheduled_sync() if scheduled else nullcontext():
            self._sync(options)

    def _sync(self, options):
        from documents.connectors import active_connectors, get_connectors
        from documents.models import HarvestRun

        stage = options["stage"]
        trigger = options["trigger"]
        requested_mode = options["mode"] or (
            "auto" if trigger == HarvestRun.Trigger.SCHEDULER else "full"
        )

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
                source = connector.source
                runs[connector.slug] = HarvestRun.objects.create(
                    source=source,
                    trigger=trigger,
                    # Only a harvest is a full sync: recording another stage as one
                    # would postpone the scheduler's daily full harvest.
                    mode=(
                        _resolve_mode(requested_mode, source)
                        if stage in ("harvest", "all")
                        else HarvestRun.Mode.QUICK
                    ),
                )

        self._started = time.monotonic()
        try:
            if stage in ("harvest", "all"):
                self._run_harvest(connectors, runs, concurrent=bool(options["all"]))
            if stage in ("ocr", "all"):
                self._run_ocr(runs)
            if stage in ("titles", "all"):
                self._run_titles()
            if stage in ("embed", "all"):
                self._run_embed(runs, only=options["document"])
            if stage in ("summarize", "all"):
                self._run_summarize(runs)
            if stage in ("alerts", "all"):
                self._run_alerts()
            if stage in ("housekeeping", "all"):
                self._run_housekeeping()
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
                    executor.submit(
                        self._harvest_one, connector, _is_quick(runs[connector.slug])
                    ): connector
                    for connector in connectors
                }
                for future in as_completed(futures):
                    connector = futures[future]
                    self._record(connector, runs[connector.slug], future.result())
            return

        for connector in connectors:
            run = runs[connector.slug]
            self._record(connector, run, self._harvest_one(connector, _is_quick(run)))

    def _harvest_one(self, connector, quick: bool):
        """Run one connector's harvest; return (summary, error) — never raise.

        Returns ``(None, error_text)`` when the connector raised, so the
        caller can record the failure on the run record. Harvesting itself
        does touch the database; what must stay out of worker threads is
        writing ``HarvestRun`` rows / passing ORM objects across threads.
        """
        from documents.services.etl import harvest_source

        try:
            return harvest_source(connector, quick=quick), None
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
            f"  {connector.slug} ({run.mode}): pages={summary.pages_visited} "
            f"created={summary.documents_created} "
            f"extracted={summary.extracted} "
            f"skipped={summary.duplicates_skipped} "
            f"backed_off={summary.backed_off} "
            f"non_english={summary.non_english} errors={len(summary.errors)}"
        )
        for err in summary.errors:
            logger.warning(err)

    def _run_ocr(self, runs):
        from documents.services.etl import read_scanned_documents

        self.stdout.write("=== Stage 2: Read scans ===")
        deadline = time.monotonic() + settings.OCR_PASS_SECONDS
        for slug, run in runs.items():
            read, failed = read_scanned_documents(source=run.source, deadline=deadline)
            run.extracted += read
            run.failed += failed
            run.save(update_fields=["extracted", "failed"])
            self.stdout.write(f"  {slug}: read={read} errors={failed}")

    def _run_titles(self):
        from documents.services.english_titles import translate_titles

        self.stdout.write("=== English titles ===")
        try:
            renamed, left = translate_titles()
        except Exception:
            # A document stays under its Amharic title until the next run.
            logger.exception("Translating titles failed")
            self.stdout.write("  FAILED (see logs)")
            return
        self.stdout.write(f"  translated={renamed} left={left}")

    def _run_embed(self, runs, only=None):
        from documents.services.etl import embed_pending_documents

        self.stdout.write("=== Stage 3: Embed ===")
        deadline = min(
            time.monotonic() + settings.EMBED_PASS_SECONDS,
            self._started + EMBED_STAGE_LATEST_START_OFFSET,
        )
        for slug, run in runs.items():
            embed_ok, embed_err = embed_pending_documents(
                source=run.source, deadline=deadline, only=only
            )
            run.embedded = embed_ok
            run.failed += embed_err
            run.save(update_fields=["embedded", "failed"])
            self.stdout.write(f"  {slug}: embedded={embed_ok} errors={embed_err}")

    def _run_summarize(self, runs):
        from documents.services.etl import summarize_pending_documents

        self.stdout.write("=== Stage 4: Summarize ===")
        for slug, run in runs.items():
            summary_ok, summary_err = summarize_pending_documents(source=run.source)
            run.summarized = summary_ok
            run.failed += summary_err
            run.save(update_fields=["summarized", "failed"])
            self.stdout.write(f"  {slug}: summaries={summary_ok} errors={summary_err}")

    def _run_alerts(self):
        from alerts.services.delivery import process_alert_deliveries

        self.stdout.write("=== Stage 5: Alerts ===")
        try:
            counts = process_alert_deliveries()
        except Exception:
            # Alert delivery must never fail the sync that fed it.
            logger.exception("Alert delivery pass failed")
            self.stdout.write("  FAILED (see logs)")
            return
        self.stdout.write("  " + " ".join(f"{k}={v}" for k, v in counts.items()))

    def _run_housekeeping(self):
        from users.housekeeping import prune_expired

        self.stdout.write("=== Stage 6: Housekeeping ===")
        try:
            counts = prune_expired()
        except Exception:
            # Cleanup must never fail the sync it rides on.
            logger.exception("Housekeeping pass failed")
            self.stdout.write("  FAILED (see logs)")
            return
        self.stdout.write(
            "  deleted " + " ".join(f"{k}={v}" for k, v in counts.items())
        )


def _resolve_mode(requested: str, source) -> str:
    from documents.models import HarvestRun

    if requested != "auto":
        return requested
    recent_full = HarvestRun.objects.filter(
        source=source,
        mode=HarvestRun.Mode.FULL,
        finished_at__gte=timezone.now() - FULL_SYNC_INTERVAL,
    ).exists()
    return HarvestRun.Mode.QUICK if recent_full else HarvestRun.Mode.FULL


def _is_quick(run) -> bool:
    return run.mode == "quick"
