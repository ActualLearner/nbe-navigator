"""sync_docs management command — selection, stages, concurrency."""

from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from documents.connectors import CONNECTOR_REGISTRY
from documents.connectors.mor import MoRConnector
from documents.services.pdf_harvester import HarvestSummary
from documents.tests.factories import seed_sources


class _NbeConnector:
    slug = "nbe"

    def __init__(self, **kwargs):
        pass

    @property
    def source(self):
        from documents.tests.factories import source

        return source("nbe")


class _EsxConnector:
    slug = "esx"

    def __init__(self, **kwargs):
        pass

    @property
    def source(self):
        from documents.tests.factories import source

        return source("esx")


HARVEST = "documents.services.etl.harvest_source"
EMBED = "documents.services.etl.embed_pending_documents"
SUMMARIZE = "documents.services.etl.summarize_pending_documents"


class SyncDocsSelectionTests(TestCase):
    def test_requires_source_or_all(self):
        with self.assertRaises(CommandError):
            call_command("sync_docs")

    def test_unknown_source_raises(self):
        with self.assertRaises(ValueError):
            call_command("sync_docs", "--source", "nope")

    def test_stage_harvest_only_runs_harvest(self):
        with (
            patch(HARVEST, return_value=HarvestSummary()) as mock_harvest,
            patch(EMBED, return_value=(0, 0)) as mock_embed,
            patch(SUMMARIZE, return_value=(0, 0)) as mock_summarize,
        ):
            call_command("sync_docs", "--source", "nbe", "--stage", "harvest")

        # nbe registers two connectors (PDF listings + HTML pages, #70).
        self.assertEqual(mock_harvest.call_count, 2)
        mock_embed.assert_not_called()
        mock_summarize.assert_not_called()

    def test_stage_embed_only_runs_embed(self):
        with (
            patch(HARVEST, return_value=HarvestSummary()) as mock_harvest,
            patch(EMBED, return_value=(0, 0)) as mock_embed,
            patch(SUMMARIZE, return_value=(0, 0)) as mock_summarize,
        ):
            call_command("sync_docs", "--source", "nbe", "--stage", "embed")

        mock_harvest.assert_not_called()
        self.assertEqual(mock_embed.call_count, 1)
        mock_summarize.assert_not_called()

    def test_default_stage_runs_all(self):
        with (
            patch(HARVEST, return_value=HarvestSummary()) as mock_harvest,
            patch(EMBED, return_value=(0, 0)) as mock_embed,
            patch(SUMMARIZE, return_value=(0, 0)) as mock_summarize,
        ):
            call_command("sync_docs", "--source", "nbe")

        # Both nbe connectors (PDF + HTML pages) harvest; embed/summarize
        # still run once per source.
        self.assertEqual(mock_harvest.call_count, 2)
        self.assertEqual(mock_embed.call_count, 1)
        self.assertEqual(mock_summarize.call_count, 1)


class SyncDocsAllTests(TestCase):
    def setUp(self):
        # The test DB runs the 0005 data migration, so all four sources exist.
        seed_sources()

    def test_all_runs_connectors_concurrently(self):
        """--all harvests every active, registered source through a pool."""
        with (
            patch.dict(
                CONNECTOR_REGISTRY,
                {"esx": (_EsxConnector,), "mor": (MoRConnector,)},
            ),
            patch(
                HARVEST, return_value=HarvestSummary(pages_visited=1)
            ) as mock_harvest,
            patch(EMBED, return_value=(0, 0)),
            patch(SUMMARIZE, return_value=(0, 0)),
        ):
            call_command("sync_docs", "--all")

        harvested_slugs = {call.args[0].slug for call in mock_harvest.call_args_list}
        self.assertEqual(harvested_slugs, {"nbe", "esx", "ecma", "mor"})

    def test_all_one_failing_connector_does_not_block_others(self):
        """A connector that raises must not prevent other sources from syncing."""
        results = {"calls": []}

        def fake_harvest(connector, **kwargs):
            results["calls"].append(connector.slug)
            if connector.slug == "nbe":
                raise RuntimeError("nbe exploded")
            return HarvestSummary(pages_visited=2, documents_created=1)

        with (
            patch.dict(
                CONNECTOR_REGISTRY,
                {"esx": (_EsxConnector,), "mor": (MoRConnector,)},
            ),
            patch(HARVEST, side_effect=fake_harvest),
            patch(EMBED, return_value=(0, 0)),
            patch(SUMMARIZE, return_value=(0, 0)),
        ):
            call_command("sync_docs", "--all")

        self.assertEqual(set(results["calls"]), {"nbe", "esx", "ecma", "mor"})
