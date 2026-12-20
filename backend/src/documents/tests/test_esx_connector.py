"""ESX connector (#71, D8) — WordPress PDF seeds on esx.et."""

from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase

from documents.connectors import get_connector
from documents.connectors.base import PdfSeed
from documents.connectors.esx import ESX_CATEGORY_VOCAB, ESX_PDF_SEEDS, ESXConnector
from documents.models import Document, Source
from documents.services.pdf_harvester import register_document
from documents.tests import factories

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "esx"

REGULATORY_FRAMEWORK_URL = "https://esx.et/news-and-resources/regulatory-framework/"
NEWSLETTER_URL = "https://esx.et/news-and-resources/newsletter-2/"


class _FakeSession:
    """Maps each request URL to a canned fixture HTML body."""

    def __init__(self, pages: dict[str, str]):
        self.pages = pages
        self.requested: list[str] = []

    def get(self, url, timeout=None, **kwargs):
        self.requested.append(url)
        # Non-paginated ESX pages re-serve the same content for ?sf_paged=N;
        # map any pagination back onto the bare fixture URL.
        parts = urlsplit(url)
        query = {k: v for k, v in parse_qsl(parts.query) if k != "sf_paged"}
        response = self.pages[urlunsplit(parts._replace(query=urlencode(query)))]
        return type(
            "_Response", (), {"text": response, "raise_for_status": lambda s: None}
        )()


def _esx_session() -> _FakeSession:
    return _FakeSession(
        {
            REGULATORY_FRAMEWORK_URL: (
                FIXTURES_DIR / "regulatory-framework.html"
            ).read_text(),
            NEWSLETTER_URL: (FIXTURES_DIR / "newsletter.html").read_text(),
        }
    )


class EsxSeedConfigTests(TestCase):
    def test_seeds_cover_regulatory_framework_and_newsletter(self):
        categories = {seed.category for seed in ESX_PDF_SEEDS}
        self.assertEqual(categories, {"Regulatory Framework", "Newsletter"})

    def test_seed_urls_are_esx_listing_pages(self):
        urls = {seed.url for seed in ESX_PDF_SEEDS}
        self.assertEqual(
            urls,
            {REGULATORY_FRAMEWORK_URL, NEWSLETTER_URL},
        )

    def test_no_duplicate_seed_urls(self):
        urls = [seed.url for seed in ESX_PDF_SEEDS]
        self.assertEqual(len(urls), len(set(urls)))

    def test_press_release_html_pages_are_not_mixed_in(self):
        # Press releases are HTML posts — out of scope until an html_page
        # connector lands; every seed must be a PDF listing page.
        for seed in ESX_PDF_SEEDS:
            self.assertIsInstance(seed, PdfSeed)

    def test_vocab_names_cover_exactly_the_seed_categories(self):
        self.assertEqual(
            {entry["name"] for entry in ESX_CATEGORY_VOCAB},
            {seed.category for seed in ESX_PDF_SEEDS},
        )

    def test_regulatory_framework_has_aliases(self):
        entry = next(
            e for e in ESX_CATEGORY_VOCAB if e["name"] == "Regulatory Framework"
        )
        self.assertIn("rulebook", entry["aliases"])


class EsxConnectorDiscoveryTests(TestCase):
    def setUp(self):
        # The connector sleeps INTER_REQUEST_DELAY between page fetches; skip it.
        patcher = patch("documents.connectors.base.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def _discover(self):
        connector = ESXConnector(session=_esx_session())
        items = list(connector.discover())
        self.assertEqual(connector.errors, [])
        return items

    def test_discovers_all_pdf_links_from_fixtures(self):
        items = self._discover()
        self.assertEqual(len(items), 10)  # 9 regulatory + 1 newsletter

    def test_categories_match_their_seed(self):
        items = self._discover()
        by_category = {item.category for item in items}
        self.assertEqual(by_category, {"Regulatory Framework", "Newsletter"})
        for item in items:
            if item.source_url == (
                "https://esx.et/wp-content/uploads/2026/07/"
                "ESX-Quarterly-Newsletter-Q4.pdf"
            ):
                self.assertEqual(item.category, "Newsletter")

    def test_relative_urls_resolved_against_esx_et(self):
        items = self._discover()
        for item in items:
            self.assertTrue(item.source_url.startswith("https://esx.et/"))

    def test_upload_dates_parsed_from_wp_upload_path(self):
        items = {i.source_url: i for i in self._discover()}
        rulebook = items[
            "https://esx.et/wp-content/uploads/2025/02/"
            "RULEBOOKOFTHEETHIOPIANSECURITIESEXCHANGE2024.pdf"
        ]
        self.assertEqual(rulebook.upload_year, 2025)
        self.assertEqual(rulebook.upload_month, 2)
        manual = items[
            "https://esx.et/wp-content/uploads/2026/07/Main-Market-Manual-1.pdf"
        ]
        self.assertEqual(manual.upload_year, 2026)
        self.assertEqual(manual.upload_month, 7)

    def test_all_discovered_items_are_file_kind(self):
        for item in self._discover():
            self.assertEqual(item.doc_kind, Document.DocKind.FILE)


class EsxRegistrationTests(TestCase):
    def setUp(self):
        patcher = patch("documents.connectors.base.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)
        factories.seed_sources()

    def test_registration_creates_file_documents_tagged_esx(self):
        connector = ESXConnector(session=_esx_session())
        esx = Source.objects.get(slug="esx")
        created = 0
        for item in connector.discover():
            _, was_created = register_document(item, source=esx)
            created += int(was_created)

        self.assertEqual(created, 10)
        document = Document.objects.get(
            source_url=(
                "https://esx.et/wp-content/uploads/2026/07/Main-Market-Manual-1.pdf"
            )
        )
        self.assertEqual(document.source, esx)
        self.assertEqual(document.doc_kind, Document.DocKind.FILE)
        self.assertEqual(document.category, "Regulatory Framework")

    def test_reharvest_is_idempotent_on_source_url(self):
        connector = ESXConnector(session=_esx_session())
        esx = Source.objects.get(slug="esx")
        for item in connector.discover():
            register_document(item, source=esx)

        second_connector = ESXConnector(session=_esx_session())
        new_count = 0
        for item in second_connector.discover():
            _, was_created = register_document(item, source=esx)
            new_count += int(was_created)

        self.assertEqual(new_count, 0)
        self.assertEqual(Document.objects.filter(source=esx).count(), 10)


class EsxRegistryTests(TestCase):
    def test_get_connector_returns_esx_connector(self):
        connector = get_connector("esx")
        self.assertIsInstance(connector, ESXConnector)

    def test_connector_slug_is_esx(self):
        self.assertEqual(ESXConnector.slug, "esx")


class EsxCategoryVocabMigrationTests(TransactionTestCase):
    migrate_from = [("documents", "0008_document_content_hash")]
    migrate_to = [("documents", "0009_esx_category_vocab")]

    def _migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def test_esx_row_is_seeded_with_full_vocabulary(self):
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

        self.assertEqual(esx.category_vocab, list(ESX_CATEGORY_VOCAB))
