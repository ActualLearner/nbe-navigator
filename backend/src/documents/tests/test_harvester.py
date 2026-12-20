"""Connector discovery behaviour — pagination and page-walking."""

from unittest.mock import patch

from django.test import TestCase

from documents.connectors import base as connectors_base
from documents.connectors.base import SF_PAGED_PARAM, PdfSeed, WordPressConnector
from documents.connectors.nbe import NBE_PDF_SEEDS, NbePdfConnector
from documents.services.pdf_harvester import register_document


class _FakeResponse:
    def __init__(self, text: str):
        self.text = text

    def raise_for_status(self):
        return None


class _FakePagedSession:
    """Maps each ?sf_paged=N request to a canned HTML body.

    ``pages`` is a dict keyed by page number (1-based). A request without the
    param is treated as page 1. Records every URL requested so tests can assert
    the loop stopped instead of walking forever.
    """

    def __init__(self, pages: dict[int, str], fallback: str = "Nothing Found"):
        self.pages = pages
        self.fallback = fallback
        self.requested: list[str] = []

    def get(self, url, timeout=None, **kwargs):
        self.requested.append(url)
        page = 1
        if f"{SF_PAGED_PARAM}=" in url:
            page = int(url.split(f"{SF_PAGED_PARAM}=")[1].split("&")[0])
        return _FakeResponse(self.pages.get(page, self.fallback))


def _pdf_anchor(url: str, text: str) -> str:
    return f'<a href="{url}">{text}</a>'


class _DirectivesConnector(WordPressConnector):
    """WordPress connector with a single Directives seed."""

    seeds = (PdfSeed("Directives", "https://nbe.gov.et/mandates/directives/"),)


class ConnectorPaginationTests(TestCase):
    def setUp(self):
        # The connector sleeps INTER_REQUEST_DELAY between page fetches; skip it.
        patcher = patch("documents.connectors.base.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_walks_all_pages_until_nothing_found(self):
        base = "https://nbe.gov.et/uploads/2025/01"
        pages = {
            1: _pdf_anchor(f"{base}/doc1.pdf", "Doc 1")
            + _pdf_anchor(f"{base}/doc2.pdf", "Doc 2"),
            2: _pdf_anchor(f"{base}/doc3.pdf", "Doc 3")
            + _pdf_anchor(f"{base}/doc4.pdf", "Doc 4"),
            3: "<p>Nothing Found</p>",
        }
        session = _FakePagedSession(pages)

        connector = _DirectivesConnector(session=session)
        items = list(connector.discover())

        # All four documents across pages 1 and 2 were discovered.
        self.assertEqual(len(items), 4)
        # Visited pages 1, 2, and 3 (the empty terminator) — then stopped.
        self.assertEqual(connector.pages_visited, 3)
        self.assertEqual(len(session.requested), 3)

    def test_non_paginated_page_stops_after_no_new_links(self):
        # A page that ignores ?sf_paged and re-serves the same content must not
        # loop forever — the zero-new-links guard terminates it.
        body = _pdf_anchor("https://nbe.gov.et/uploads/a.pdf", "A") + _pdf_anchor(
            "https://nbe.gov.et/uploads/b.pdf", "B"
        )
        session = _FakePagedSession({}, fallback=body)

        connector = _DirectivesConnector(session=session)
        items = list(connector.discover())

        self.assertEqual(len(items), 2)
        self.assertEqual(connector.pages_visited, 2)  # page 1 yields 2; page 2 yields 0

    def test_follows_detail_pages_across_pages(self):
        pages = {
            1: _pdf_anchor("https://nbe.gov.et/files/slug-1/", "Slug 1"),
            2: _pdf_anchor("https://nbe.gov.et/files/slug-2/", "Slug 2"),
            3: "Nothing Found",
        }
        session = _FakePagedSession(pages)

        def fake_detail(detail_url, link_text, category, *, session, timeout):
            slug = detail_url.rstrip("/").rsplit("/", 1)[-1]
            return connectors_base.DiscoveredItem(
                source_url=f"https://nbe.gov.et/uploads/2025/02/{slug}.pdf",
                title=link_text,
                category=category,
                source_page=detail_url,
                upload_year=2025,
                upload_month=2,
            )

        with patch.object(
            connectors_base, "pdf_from_detail_page", side_effect=fake_detail
        ):
            connector = _DirectivesConnector(session=session)
            items = list(connector.discover())

        self.assertEqual(len(items), 2)
        urls = {item.source_url for item in items}
        self.assertEqual(
            urls,
            {
                "https://nbe.gov.et/uploads/2025/02/slug-1.pdf",
                "https://nbe.gov.et/uploads/2025/02/slug-2.pdf",
            },
        )

    def test_max_pages_cap_records_error(self):
        # Every page returns fresh links, so only the cap can stop it.
        session = _FakePagedSession({})
        counter = {"n": 0}

        def endless_get(url, timeout=None, **kwargs):
            counter["n"] += 1
            n = counter["n"]
            return _FakeResponse(
                _pdf_anchor(f"https://nbe.gov.et/uploads/doc{n}.pdf", f"Doc {n}")
            )

        session.get = endless_get

        connector = _DirectivesConnector(session=session)
        connector.max_pages = 5
        list(connector.discover())

        self.assertEqual(connector.pages_visited, 5)
        self.assertTrue(any("max_pages" in e for e in connector.errors))


class ConnectorRegistryTests(TestCase):
    def test_get_connector_returns_registered_connector(self):
        from documents.connectors import get_connector

        connector = get_connector("nbe")
        self.assertIsInstance(connector, NbePdfConnector)

    def test_get_connector_unknown_slug_raises(self):
        from documents.connectors import get_connector

        with self.assertRaises(ValueError):
            get_connector("nonexistent")

    def test_active_connectors_skips_sources_without_connectors(self):
        from documents.connectors import active_connectors

        # All four sources are seeded active; every source now has a
        # connector. nbe registers two (PDF listings + HTML pages, #70),
        # esx one (#71), ecma one (#72), mor one (#73).
        connectors = active_connectors()
        self.assertEqual(
            [c.slug for c in connectors], ["nbe", "nbe", "esx", "ecma", "mor"]
        )


class NbePdfConnectorTests(TestCase):
    def test_nbe_connector_exposes_nbe_seed_config(self):
        connector = NbePdfConnector()
        self.assertEqual(connector.slug, "nbe")
        self.assertEqual(tuple(connector.seeds), NBE_PDF_SEEDS)

    def test_nbe_connector_source_is_the_nbe_row(self):
        connector = NbePdfConnector()
        self.assertEqual(connector.source.slug, "nbe")


class TitleNormalizationTests(TestCase):
    """NBE's theme glues a listing date into anchor text (#94).

    Discovery must strip the trailing date before it becomes
    Document.title, and capture the stripped value as a listing-date
    signal rather than treating it as the document's own date.
    """

    def setUp(self):
        patcher = patch("documents.connectors.base.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def _discover(self, body: str) -> list[connectors_base.DiscoveredItem]:
        session = _FakePagedSession({}, fallback=body)
        connector = _DirectivesConnector(session=session)
        return list(connector.discover())

    def test_direct_pdf_link_text_loses_trailing_date(self):
        body = _pdf_anchor(
            "https://nbe.gov.et/uploads/2025/12/sbb-98.pdf",
            "DIRECTIVE NO. SBB/98/2025 December 31, 2025",
        )
        items = self._discover(body)

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].title, "DIRECTIVE NO. SBB/98/2025")

    def test_stripped_value_is_captured_as_listing_date_signal(self):
        body = _pdf_anchor(
            "https://nbe.gov.et/uploads/2023/04/fis-02.pdf",
            "FIS/02/2020 April 25, 2023",
        )
        items = self._discover(body)

        self.assertEqual(items[0].title, "FIS/02/2020")
        self.assertEqual(items[0].listing_date, "April 25, 2023")

    def test_glued_suffix_without_separator_is_stripped(self):
        body = _pdf_anchor(
            "https://nbe.gov.et/uploads/2025/01/glued.pdf",
            "DIRECTIVE NO. SBB/81/2021December 31, 2025",
        )
        items = self._discover(body)

        self.assertEqual(items[0].title, "DIRECTIVE NO. SBB/81/2021")
        self.assertEqual(items[0].listing_date, "December 31, 2025")

    def test_clean_title_is_left_alone(self):
        body = _pdf_anchor(
            "https://nbe.gov.et/uploads/2024/07/clean.pdf", "Annual Report 2023/24"
        )
        items = self._discover(body)

        self.assertEqual(items[0].title, "Annual Report 2023/24")
        self.assertIsNone(items[0].listing_date)

    def test_filename_fallback_title_is_normalized_too(self):
        # Anchor text is empty; the filename fallback becomes the title.
        body = '<a href="https://nbe.gov.et/uploads/2025/03/directive.pdf"> </a>'
        items = self._discover(body)

        self.assertEqual(items[0].title, "directive.pdf")
        self.assertIsNone(items[0].listing_date)

    def test_title_that_is_only_a_date_falls_back_to_filename(self):
        body = _pdf_anchor(
            "https://nbe.gov.et/uploads/2026/03/notice.pdf", "March 3, 2026"
        )
        items = self._discover(body)

        self.assertEqual(items[0].title, "notice.pdf")
        self.assertEqual(items[0].listing_date, "March 3, 2026")

    def test_detail_page_link_text_is_normalized(self):
        class _DetailSession:
            def __init__(self, responses):
                self.responses = responses

            def get(self, url, timeout=None, **kwargs):
                return _FakeResponse(self.responses.get(url, "<p>Nothing Found</p>"))

        session = _DetailSession(
            {
                "https://nbe.gov.et/mandates/directives/": _pdf_anchor(
                    "https://nbe.gov.et/files/slug-1/", "Some Notice March 3, 2026"
                ),
                "https://nbe.gov.et/files/slug-1/": _pdf_anchor(
                    "https://nbe.gov.et/uploads/2026/03/x.pdf", "PDF"
                ),
            }
        )

        connector = _DirectivesConnector(session=session)
        items = list(connector.discover())

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].title, "Some Notice")
        self.assertEqual(items[0].listing_date, "March 3, 2026")


class RegisterDocumentTests(TestCase):
    def _item(self, url: str, title: str = "X", **kwargs):
        return connectors_base.DiscoveredItem(
            source_url=url,
            title=title,
            category="Directives",
            source_page="https://nbe.gov.et/mandates/directives/",
            upload_year=2025,
            upload_month=3,
            **kwargs,
        )

    def test_registration_stores_clean_title_and_listing_signal_flows_through(
        self,
    ):
        """#94 regression: discovery → register → extract end to end.

        A glued listing date never reaches Document.title, and once the
        PDF's own date is extracted it wins over the listing signal.
        """
        from datetime import date

        from documents.services.etl import persist_extracted_markdown
        from documents.tests.factories import source as source_factory

        nbe = source_factory("nbe")
        body = _pdf_anchor(
            "https://nbe.gov.et/uploads/2023/04/fis-02.pdf",
            "FIS/02/2020 April 25, 2023",
        )
        session = _FakePagedSession({}, fallback=body)
        item = next(iter(_DirectivesConnector(session=session).discover()))

        document, created = register_document(item, source=nbe)

        self.assertTrue(created)
        self.assertEqual(document.title, "FIS/02/2020")

        # The PDF cover page carries the document's true date.
        persist_extracted_markdown(
            document,
            "# FIS\n\n## Page 1\n\nIssued this 5th day of December, 2020.",
            listing_date=item.listing_date,
        )
        document.refresh_from_db()
        self.assertEqual(document.publication_date, date(2020, 12, 5))

    def test_register_document_tags_item_with_connector_source(self):
        from documents.tests.factories import source

        nbe = source("nbe")
        item = self._item("https://nbe.gov.et/uploads/2025/03/x.pdf")
        document, created = register_document(item, source=nbe)
        self.assertTrue(created)
        self.assertEqual(document.source, nbe)
        self.assertEqual(document.source_url, item.source_url)
        self.assertEqual(document.doc_kind, "file")

    def test_register_document_is_idempotent_on_source_url(self):
        from documents.tests.factories import source

        nbe = source("nbe")
        item = self._item("https://nbe.gov.et/uploads/2025/03/y.pdf")
        register_document(item, source=nbe)
        document, created = register_document(item, source=nbe)
        self.assertFalse(created)
        self.assertEqual(document.source_url, item.source_url)
