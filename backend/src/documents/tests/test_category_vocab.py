"""Source-owned category vocabulary (#95).

The vocabulary is data on the Source row: a list of ``{name, aliases}``
entries. Names are the exact ``Document.category`` strings retrieval filters
on; aliases are synonym phrases chat's question signals must also recognize.
"""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase

from documents.connectors.ecma import ECMA_CATEGORY_VOCAB
from documents.connectors.esx import ESX_CATEGORY_VOCAB
from documents.connectors.mor import MOR_CATEGORY_VOCAB
from documents.connectors.nbe import NBE_CATEGORY_VOCAB, NBE_PDF_SEEDS
from documents.models import Source
from documents.services.vocabulary import active_category_vocab
from documents.tests import factories


class SourceCategoryVocabFieldTests(TestCase):
    def test_defaults_to_empty_list(self):
        source = Source.objects.create(
            slug="vocabtest",
            name="Test Source",
            institution="Test Institution",
            homepage_url="https://example.com/",
        )
        self.assertEqual(source.category_vocab, [])

    def test_entry_shape_is_name_plus_alias_list(self):
        for entry in NBE_CATEGORY_VOCAB:
            self.assertEqual(
                set(entry),
                {"name", "aliases"},
                f"bad vocabulary entry shape: {entry!r}",
            )
            self.assertIsInstance(entry["name"], str)
            self.assertIsInstance(entry["aliases"], list)

    def test_names_cover_exactly_the_seed_categories(self):
        # Retrieval filters on Document.category strings; every declared name
        # must match a real seed-declared category and vice versa.
        self.assertEqual(
            {entry["name"] for entry in NBE_CATEGORY_VOCAB},
            {seed.category for seed in NBE_PDF_SEEDS},
        )


class CategoryVocabSeedMigrationTests(TransactionTestCase):
    migrate_from = [("documents", "0006_harvestrun")]
    migrate_to = [("documents", "0007_source_category_vocab")]

    def _migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def test_nbe_row_is_seeded_with_full_vocabulary(self):
        old_apps = self._migrate(self.migrate_from)
        OldSource = old_apps.get_model("documents", "Source")
        OldSource.objects.get_or_create(
            slug="nbe",
            defaults={
                "name": "National Bank of Ethiopia",
                "institution": "National Bank of Ethiopia",
                "homepage_url": "https://nbe.gov.et/",
            },
        )

        new_apps = self._migrate(self.migrate_to)
        Source = new_apps.get_model("documents", "Source")
        nbe = Source.objects.get(slug="nbe")

        self.assertEqual(nbe.category_vocab, list(NBE_CATEGORY_VOCAB))

    def test_other_sources_get_empty_vocabulary(self):
        # Seed at the old state: TransactionTestCase flushes tables between
        # tests, so 0005's data migration may not have re-run (see
        # HarvestRunMigrationTests for the same workaround).
        old_apps = self._migrate(self.migrate_from)
        OldSource = old_apps.get_model("documents", "Source")
        OldSource.objects.get_or_create(
            slug="esx",
            defaults={
                "name": "Ethiopian Securities Exchange",
                "institution": "Ethiopian Securities Exchange",
                "homepage_url": "https://esx.et/",
            },
        )

        new_apps = self._migrate(self.migrate_to)
        Source = new_apps.get_model("documents", "Source")
        esx = Source.objects.get(slug="esx")
        self.assertEqual(esx.category_vocab, [])


class ActiveCategoryVocabLookupTests(TestCase):
    def test_returns_seeded_source_vocabulary(self):
        factories.seed_sources()
        vocab = active_category_vocab()
        # All seeded connector sources contribute their declared vocabulary
        # (nbe since 0007, esx since 0009, mor since 0010, ecma since 0011).
        self.assertEqual(
            {entry["name"] for entry in vocab},
            {entry["name"] for entry in NBE_CATEGORY_VOCAB}
            | {entry["name"] for entry in ESX_CATEGORY_VOCAB}
            | {entry["name"] for entry in MOR_CATEGORY_VOCAB}
            | {entry["name"] for entry in ECMA_CATEGORY_VOCAB},
        )
        # "Directives" is declared by both ecma and nbe; sources are walked
        # in slug order, so ecma's declaration wins the dedupe.
        directives = [e for e in vocab if e["name"] == "Directives"]
        self.assertEqual(len(directives), 1)
        self.assertEqual(directives[0]["aliases"], ["directive", "ecma directives"])

    def test_aggregates_across_multiple_active_sources(self):
        factories.seed_sources()
        Source.objects.create(
            slug="fakegov",
            name="Fake Government Body",
            institution="Fake Government Body",
            homepage_url="https://fake.gov.et/",
            category_vocab=[{"name": "Circular", "aliases": ["circulars"]}],
        )
        vocab = active_category_vocab()
        names = {entry["name"] for entry in vocab}
        self.assertIn("Directives", names)
        self.assertIn("Circular", names)
        circular = next(e for e in vocab if e["name"] == "Circular")
        self.assertEqual(circular["aliases"], ["circulars"])

    def test_inactive_sources_are_excluded(self):
        factories.source("nbe")
        Source.objects.create(
            slug="sleepy",
            name="Sleepy Source",
            institution="Sleepy Source",
            homepage_url="https://sleepy.gov.et/",
            active=False,
            category_vocab=[{"name": "Ghost Papers", "aliases": []}],
        )
        names = {entry["name"] for entry in active_category_vocab()}
        self.assertIn("Directives", names)
        self.assertNotIn("Ghost Papers", names)

    def test_duplicate_names_keep_first_declaration(self):
        factories.seed_sources()
        Source.objects.create(
            slug="zdupe",
            name="Duplicate Declarer",
            institution="Duplicate Declarer",
            homepage_url="https://dupe.gov.et/",
            category_vocab=[
                {"name": "Guidelines", "aliases": ["duplicate alias"]},
                {"name": "Only Ours", "aliases": []},
            ],
        )
        guidelines = [e for e in active_category_vocab() if e["name"] == "Guidelines"]
        self.assertEqual(len(guidelines), 1)
        # The first declaration wins — ecma's seeded entry (0009+ order), not
        # zdupe's.
        self.assertEqual(guidelines[0]["aliases"], ["guideline"])
