"""NBE informational HTML pages connector (#70, D3)."""

from django.test import TestCase

from documents.connectors import (
    CONNECTOR_REGISTRY,
    active_connectors,
    get_connector,
    get_connectors,
)
from documents.connectors.nbe import NBE_HTML_SEEDS, NbeHtmlPagesConnector
from documents.models import Document


class NbeHtmlSeedsTests(TestCase):
    def test_seed_count_in_configured_range(self):
        self.assertTrue(3 <= len(NBE_HTML_SEEDS) <= 8)

    def test_seeds_are_nbe_informational_pages(self):
        for seed in NBE_HTML_SEEDS:
            self.assertTrue(seed.url.startswith("https://nbe.gov.et/"))
            self.assertTrue(seed.title)
            self.assertTrue(seed.category)

    def test_no_duplicate_urls(self):
        urls = [seed.url for seed in NBE_HTML_SEEDS]
        self.assertEqual(len(urls), len(set(urls)))


class NbeHtmlPagesConnectorTests(TestCase):
    def test_discover_yields_html_page_items_without_http(self):
        """Discovery is static config — no fetch happens until extraction."""
        connector = NbeHtmlPagesConnector()

        class _ExplodingSession:
            def get(self, *args, **kwargs):
                raise AssertionError("discover() must not make HTTP calls")

        connector.session = _ExplodingSession()
        items = list(connector.discover())

        self.assertEqual(len(items), len(NBE_HTML_SEEDS))
        for item in items:
            self.assertEqual(item.doc_kind, Document.DocKind.HTML_PAGE)
            self.assertEqual(item.category, "About")

    def test_discovered_urls_match_seeds(self):
        connector = NbeHtmlPagesConnector()
        items = list(connector.discover())
        self.assertEqual(
            {item.source_url for item in items},
            {seed.url for seed in NBE_HTML_SEEDS},
        )


class RegistryMultipleConnectorsPerSourceTests(TestCase):
    def test_get_connectors_returns_all_connectors_for_slug(self):
        connectors = get_connectors("nbe")
        slugs = [type(c).__name__ for c in connectors]
        self.assertIn("NbePdfConnector", slugs)
        self.assertIn("NbeHtmlPagesConnector", slugs)

    def test_get_connector_returns_primary_pdf_connector(self):
        from documents.connectors.nbe import NbePdfConnector

        self.assertIsInstance(get_connector("nbe"), NbePdfConnector)

    def test_active_connectors_include_html_pages_connector(self):
        names = {type(c).__name__ for c in active_connectors()}
        self.assertIn("NbeHtmlPagesConnector", names)

    def test_registry_values_are_tuples_of_classes(self):
        for value in CONNECTOR_REGISTRY.values():
            self.assertIsInstance(value, tuple)
