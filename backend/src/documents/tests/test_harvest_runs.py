"""HarvestRun observability — sync_docs writes per-source run records.

Seam under test: the sync_docs management command's recording behavior.
ETL stage functions are mocked; the HarvestRun rows are the observable
output.
"""

from unittest.mock import ANY, patch

from django.core.management import call_command
from django.test import TestCase

from documents.models import HarvestRun
from documents.services.pdf_harvester import HarvestSummary
from documents.tests.factories import seed_sources, source

HARVEST = "documents.services.etl.harvest_source"
EMBED = "documents.services.etl.embed_pending_documents"
SUMMARIZE = "documents.services.etl.summarize_pending_documents"


class _EsxConnector:
    slug = "esx"

    def __init__(self, **kwargs):
        pass

    @property
    def source(self):
        return source("esx")


class _MorConnector:
    slug = "mor"

    def __init__(self, **kwargs):
        pass

    @property
    def source(self):
        return source("mor")


class SyncDocsHarvestRunTests(TestCase):
    def setUp(self):
        # The test DB runs the 0005 data migration, so all four sources exist.
        seed_sources()

    def test_harvest_stage_writes_per_source_run_with_counts(self):
        summary = HarvestSummary(
            pages_visited=4,
            pdf_links_found=6,
            documents_created=3,
            duplicates_skipped=3,
            extracted=2,
            errors=["boom"],
        )
        with patch(HARVEST, return_value=summary):
            call_command("sync_docs", "--source", "nbe", "--stage", "harvest")

        run = HarvestRun.objects.get(source=source("nbe"))
        self.assertEqual(run.trigger, "cli")
        # Both nbe connectors (PDF + HTML pages, #70) record into the same
        # per-source run, so the counts are doubled.
        self.assertEqual(run.discovered, 12)
        self.assertEqual(run.new_documents, 6)
        self.assertEqual(run.extracted, 4)
        self.assertEqual(run.failed, 2)
        self.assertIn("boom", run.errors)
        self.assertIsNotNone(run.started_at)
        self.assertIsNotNone(run.finished_at)

    def test_trigger_flag_is_recorded_on_run(self):
        with patch(HARVEST, return_value=HarvestSummary()):
            call_command(
                "sync_docs",
                "--source",
                "nbe",
                "--stage",
                "harvest",
                "--trigger",
                "scheduler",
            )

        run = HarvestRun.objects.get(source=source("nbe"))
        self.assertEqual(run.trigger, "scheduler")

    def test_embed_and_summarize_stages_update_run_counts(self):
        with (
            patch(
                HARVEST,
                return_value=HarvestSummary(
                    pages_visited=1, pdf_links_found=2, documents_created=2, extracted=2
                ),
            ),
            patch(EMBED, return_value=(5, 1)) as mock_embed,
            patch(SUMMARIZE, return_value=(3, 0)) as mock_summarize,
        ):
            call_command("sync_docs", "--source", "nbe", "--stage", "all")

        mock_embed.assert_called_once()
        mock_summarize.assert_called_once()
        run = HarvestRun.objects.get(source=source("nbe"))
        self.assertEqual(run.embedded, 5)
        self.assertEqual(run.summarized, 3)
        self.assertEqual(run.failed, 1)

    def test_stage_embed_is_scoped_to_selected_source(self):
        """Regression (#67): --source must scope embed/summarize to that source.

        The merged #67 sync_docs ran embed/summarize globally, so
        ``--source nbe --stage embed`` embedded every source's pending
        documents. Per D7 the --source flag selects which sources sync; every
        stage must respect it.
        """
        nbe = source("nbe")
        source("esx")
        with (
            patch(HARVEST, return_value=HarvestSummary()),
            patch(EMBED, return_value=(0, 0)) as mock_embed,
            patch(SUMMARIZE, return_value=(0, 0)) as mock_summarize,
        ):
            call_command("sync_docs", "--source", "nbe", "--stage", "all")

        mock_embed.assert_called_once_with(source=nbe, deadline=ANY, only=None)
        mock_summarize.assert_called_once_with(source=nbe)

    def test_all_scopes_embed_and_summarize_per_source(self):
        """--all embeds/summarizes each source with its own source scoping."""
        from documents.connectors import CONNECTOR_REGISTRY

        with (
            patch.dict(
                CONNECTOR_REGISTRY, {"esx": (_EsxConnector,), "mor": (_MorConnector,)}
            ),
            patch(HARVEST, return_value=HarvestSummary()),
            patch(EMBED, return_value=(0, 0)) as mock_embed,
            patch(SUMMARIZE, return_value=(0, 0)) as mock_summarize,
        ):
            call_command("sync_docs", "--all")

        embed_sources = {c.kwargs["source"].slug for c in mock_embed.call_args_list}
        summarize_sources = {
            c.kwargs["source"].slug for c in mock_summarize.call_args_list
        }
        self.assertEqual(embed_sources, {"nbe", "esx", "ecma", "mor"})
        self.assertEqual(summarize_sources, {"nbe", "esx", "ecma", "mor"})

    def test_embed_stage_shares_one_deadline_across_sources(self):
        from documents.connectors import CONNECTOR_REGISTRY

        with (
            patch.dict(
                CONNECTOR_REGISTRY, {"esx": (_EsxConnector,), "mor": (_MorConnector,)}
            ),
            patch(HARVEST, return_value=HarvestSummary()),
            patch(EMBED, return_value=(0, 0)) as mock_embed,
            patch(SUMMARIZE, return_value=(0, 0)),
            patch(
                "documents.management.commands.sync_docs.time.monotonic",
                return_value=1234.0,
            ),
        ):
            call_command("sync_docs", "--all")

        deadlines = [call.kwargs["deadline"] for call in mock_embed.call_args_list]
        self.assertEqual(len(deadlines), 4)
        self.assertTrue(all(deadline == 1234.0 + 1200 for deadline in deadlines))

    def test_embed_stage_deadline_capped_after_long_harvest(self):
        from documents.connectors import CONNECTOR_REGISTRY

        started = 1000.0
        harvest_finished = started + 40 * 60
        with (
            patch.dict(
                CONNECTOR_REGISTRY, {"esx": (_EsxConnector,), "mor": (_MorConnector,)}
            ),
            patch(HARVEST, return_value=HarvestSummary()),
            patch("documents.services.etl.read_scanned_documents", return_value=(0, 0)),
            patch(EMBED, return_value=(0, 0)) as mock_embed,
            patch(SUMMARIZE, return_value=(0, 0)),
            patch(
                "documents.management.commands.sync_docs.time.monotonic",
                # The start, then the scan and embed stages.
                side_effect=[started, harvest_finished, harvest_finished],
            ),
        ):
            call_command("sync_docs", "--all")

        deadlines = [call.kwargs["deadline"] for call in mock_embed.call_args_list]
        self.assertEqual(len(deadlines), 4)
        self.assertTrue(all(deadline == started + 45 * 60 for deadline in deadlines))
        self.assertNotEqual(deadlines[0], harvest_finished + 1200)

    def test_connector_failure_captured_without_blocking_other_sources(self):
        results = {"calls": []}

        def fake_harvest(connector, **kwargs):
            results["calls"].append(connector.slug)
            if connector.slug == "nbe":
                raise RuntimeError("nbe exploded")
            return HarvestSummary(
                pages_visited=2, pdf_links_found=1, documents_created=1, extracted=1
            )

        from documents.connectors import CONNECTOR_REGISTRY

        with (
            patch.dict(
                CONNECTOR_REGISTRY, {"esx": (_EsxConnector,), "mor": (_MorConnector,)}
            ),
            patch(HARVEST, side_effect=fake_harvest),
            patch(EMBED, return_value=(0, 0)),
            patch(SUMMARIZE, return_value=(0, 0)),
        ):
            call_command("sync_docs", "--all")

        self.assertEqual(set(results["calls"]), {"nbe", "esx", "ecma", "mor"})

        nbe_run = HarvestRun.objects.get(source=source("nbe"))
        esx_run = HarvestRun.objects.get(source=source("esx"))
        self.assertIn("nbe exploded", nbe_run.errors)
        self.assertGreater(nbe_run.failed, 0)
        self.assertEqual(esx_run.discovered, 1)
        self.assertEqual(esx_run.new_documents, 1)

    def test_every_invocation_produces_per_source_runs(self):
        with (
            patch(HARVEST, return_value=HarvestSummary()),
            patch(EMBED, return_value=(0, 0)),
            patch(SUMMARIZE, return_value=(0, 0)),
        ):
            call_command("sync_docs", "--source", "nbe")

        self.assertEqual(HarvestRun.objects.filter(source=source("nbe")).count(), 1)

    def test_harvest_run_registered_in_admin(self):
        from django.contrib import admin

        self.assertIn(HarvestRun, admin.site._registry)
