"""ECMA connector (#72, D8) — WP Download Manager listings on ecma.gov.et.

ECMA's listing pages embed the real file URL in each download anchor's
``data-downloadurl`` attribute (research: docs/research/source-site-formats.md
§3); the "#unlock" button is front-end only and a plain GET on the
``?wpdmdl=<ID>`` URL serves the PDF directly. The unstable ``refresh``
token is stripped so ``source_url`` stays a stable dedupe key.
"""

from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.test import TestCase

from documents.connectors import get_connector
from documents.connectors.ecma import ECMA_CATEGORY_VOCAB, ECMA_PDF_SEEDS, EcmaConnector
from documents.models import Document, Source
from documents.services.pdf_harvester import register_document
from documents.tests import factories

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "ecma"

LAWS_URL = "https://ecma.gov.et/laws-regulation/"
MEDIA_URL = "https://ecma.gov.et/media/"
KNOWLEDGE_URL = "https://ecma.gov.et/knowledge-center/"

PAGE_TWO_HTML = """
<div role="tabpanel" aria-labelledby="tab-1">
  <button id="tab-1"><span class="e-n-tab-title-text">Directives</span></button>
  <table class="wpdm-all-packages-table"><tbody><tr class="__dt_row">
    <td><a class="package-title"
       href="https://ecma.gov.et/download/page-two-directive/"
    >Page Two Directive</a></td>
    <td class="__dt_col_update_date" data-order="1741132800">March 5, 2025</td>
    <td><a href="#"
       data-downloadurl="https://ecma.gov.et/download/page-two-directive/?wpdmdl=9999&amp;refresh=deadbeef">Download</a></td>
  </tr></tbody></table>
</div>
"""


def _ecma_session(**extra_pages):
    pages = {
        LAWS_URL: (FIXTURES_DIR / "laws-regulation.html").read_text(),
        MEDIA_URL: (FIXTURES_DIR / "media.html").read_text(),
        KNOWLEDGE_URL: (FIXTURES_DIR / "knowledge-center.html").read_text(),
    }
    pages.update(extra_pages)
    return _FakeSession(pages)


class _FakeSession:
    """Maps each request URL to a canned fixture HTML body.

    Exact matches win (e.g. the laws hub with ``?cp=2`` appended); any other
    paginated variant of a known URL falls back to its bare fixture, which
    makes discovery stop after yielding zero new links.
    """

    def __init__(self, pages: dict[str, str]):
        self.pages = pages
        self.requested: list[str] = []

    def get(self, url, timeout=None, **kwargs):
        self.requested.append(url)
        parts = urlsplit(url)
        query = [(k, v) for k, v in parse_qsl(parts.query) if k != "cp"]
        fallback = urlunsplit(parts._replace(query=urlencode(query)))
        response = self.pages.get(url, self.pages[fallback])
        return type(
            "_Response", (), {"text": response, "raise_for_status": lambda s: None}
        )()


class EcmaSeedConfigTests(TestCase):
    def test_seeds_cover_the_six_categories(self):
        categories = [seed.category for seed in ECMA_PDF_SEEDS]
        self.assertEqual(
            categories,
            [
                "Directives",
                "Draft Directives",
                "Proclamation",
                "Guidelines",
                "Press Release",
                "Research Publications",
            ],
        )

    def test_laws_hub_is_one_url_serving_four_category_tabs(self):
        laws_seeds = [seed for seed in ECMA_PDF_SEEDS if seed.url == LAWS_URL]
        self.assertEqual(
            {seed.category for seed in laws_seeds},
            {"Directives", "Draft Directives", "Proclamation", "Guidelines"},
        )

    def test_media_and_knowledge_center_seeds(self):
        by_category = {seed.category: seed.url for seed in ECMA_PDF_SEEDS}
        self.assertEqual(by_category["Press Release"], MEDIA_URL)
        self.assertEqual(by_category["Research Publications"], KNOWLEDGE_URL)

    def test_vocab_names_cover_exactly_the_seed_categories(self):
        self.assertEqual(
            {entry["name"] for entry in ECMA_CATEGORY_VOCAB},
            {seed.category for seed in ECMA_PDF_SEEDS},
        )

    def test_directives_have_aliases(self):
        entry = next(e for e in ECMA_CATEGORY_VOCAB if e["name"] == "Directives")
        self.assertIn("directive", entry["aliases"])


class EcmaConnectorDiscoveryTests(TestCase):
    def setUp(self):
        # The connector sleeps INTER_REQUEST_DELAY between page fetches; skip it.
        patcher = patch("documents.connectors.base.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def _discover(self, **extra_pages):
        connector = EcmaConnector(session=_ecma_session(**extra_pages))
        items = list(connector.discover())
        self.assertEqual(connector.errors, [])
        return items

    def test_discovers_all_wpdm_download_links_from_fixtures(self):
        # The live listing grows over time — assert a healthy floor, not an
        # exact count (laws rows + media rows + knowledge-center cards).
        self.assertGreaterEqual(len(self._discover()), 14)

    def test_source_urls_are_stable_wpdmdl_urls_without_refresh_token(self):
        for item in self._discover():
            self.assertIn("?wpdmdl=", item.source_url)
            self.assertNotIn("refresh=", item.source_url)

    def test_categories_follow_the_tab_each_table_sits_in(self):
        by_title = {item.title: item.category for item in self._discover()}
        self.assertEqual(
            by_title[
                "Directive on Dematerialization of Publicly Offered "
                "Securities 1047-2025 (English)"
            ],
            "Directives",
        )
        # The Amharic twin carries two wpdm row-categories but lives in the
        # Directives tab — tab wins.
        self.assertEqual(
            by_title[
                "Directive on Dematerialization of Publicly Offered "
                "Securities 1047-2025 (Amharic)"
            ],
            "Directives",
        )
        self.assertEqual(by_title["CIS Draft Directive"], "Draft Directives")
        self.assertEqual(
            by_title["Capital Market Proclamation No.1248-2021"], "Proclamation"
        )
        self.assertEqual(
            by_title[
                "GUIDANCE FOR ECMA LICENSEES ON CUSTOMER DUE DILIGENCE AND "
                "REPORTING UNDER AML/CFT"
            ],
            "Guidelines",
        )
        self.assertEqual(
            by_title[
                "NOTICE of REGISTRATION of SECURITIES of MEBA MICROFINANCE "
                "INSTITUTE S.C."
            ],
            "Press Release",
        )
        self.assertEqual(
            by_title[
                "FINAL Report - Scoping Study on the Issuance of Municipal "
                "Bonds in Ethiopia"
            ],
            "Research Publications",
        )

    def test_titles_come_from_the_row_not_the_download_button(self):
        titles = {item.title for item in self._discover()}
        self.assertNotIn("Download", titles)
        self.assertIn("Capital Market Proclamation No.1248-2021", titles)

    def test_update_dates_parsed_from_data_order_epoch(self):
        items = {item.title: item for item in self._discover()}
        directive = items[
            "Directive on Dematerialization of Publicly Offered Securities "
            "1047-2025 (English)"
        ]
        self.assertEqual((directive.upload_year, directive.upload_month), (2025, 3))
        guidance = items[
            "GUIDANCE FOR ECMA LICENSEES ON CUSTOMER DUE DILIGENCE AND "
            "REPORTING UNDER AML/CFT"
        ]
        self.assertEqual((guidance.upload_year, guidance.upload_month), (2025, 11))

    def test_items_without_a_date_row_default_to_none(self):
        # Knowledge-center cards carry no update-date cell.
        kc_items = [i for i in self._discover() if i.source_page == KNOWLEDGE_URL]
        self.assertTrue(kc_items)
        for item in kc_items:
            self.assertIsNone(item.upload_year)
            self.assertIsNone(item.upload_month)

    def test_pagination_walks_cp_pages_until_no_new_links(self):
        items = self._discover(**{f"{LAWS_URL}?cp=2": PAGE_TWO_HTML})
        titles = {item.title for item in items}
        self.assertIn("Page Two Directive", titles)
        # Live page 1 + synthetic page 2 (page-1 rows repeated = no new).
        self.assertGreaterEqual(len(items), 14)

    def test_non_paginated_page_stops_after_first_fetch(self):
        session = _ecma_session()
        connector = EcmaConnector(session=session)
        list(connector.discover())
        paginated_requests = [u for u in session.requested if "cp=" in u]
        # Every seed page re-served identical content for ?cp=2 → stop.
        self.assertTrue(all(u.endswith("cp=2") for u in paginated_requests))

    def test_all_discovered_items_are_file_kind(self):
        for item in self._discover():
            self.assertEqual(item.doc_kind, Document.DocKind.FILE)

    def test_shared_hub_page_fetched_once_per_run(self):
        session = _ecma_session()
        connector = EcmaConnector(session=session)
        list(connector.discover())
        laws_fetches = [u for u in session.requested if LAWS_URL in u]
        # Four categories share one hub URL: page 1 is fetched exactly once
        # (not once per category); ?cp=2 re-served identical content, so
        # discovery stops there instead of walking to ?cp=3.
        self.assertEqual([u for u in laws_fetches if "cp=" not in u], [LAWS_URL])
        self.assertTrue(all(u.endswith("cp=2") for u in laws_fetches if "cp=" in u))


class EcmaRegistrationTests(TestCase):
    def setUp(self):
        patcher = patch("documents.connectors.base.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)
        factories.seed_sources()

    def _harvest(self):
        connector = EcmaConnector(session=_ecma_session())
        ecma = Source.objects.get(slug="ecma")
        created = 0
        for item in connector.discover():
            _, was_created = register_document(item, source=ecma)
            created += int(was_created)
        return created

    def test_registration_creates_file_documents_tagged_ecma(self):
        self.assertGreaterEqual(self._harvest(), 14)
        document = Document.objects.get(
            source_url=(
                "https://ecma.gov.et/download/"
                "capital-market-proclamation-no-1248-2021/?wpdmdl=2758"
            )
        )
        ecma = Source.objects.get(slug="ecma")
        self.assertEqual(document.source, ecma)
        self.assertEqual(document.doc_kind, Document.DocKind.FILE)
        self.assertEqual(document.category, "Proclamation")

    def test_reharvest_is_idempotent_on_source_url(self):
        first = self._harvest()
        self.assertGreaterEqual(first, 14)
        self.assertEqual(self._harvest(), 0)
        self.assertEqual(Document.objects.filter(source__slug="ecma").count(), first)


class EcmaRegistryTests(TestCase):
    def test_get_connector_returns_ecma_connector(self):
        connector = get_connector("ecma")
        self.assertIsInstance(connector, EcmaConnector)

    def test_connector_slug_is_ecma(self):
        self.assertEqual(EcmaConnector.slug, "ecma")


class EcmaCategoryVocabMigrationTests(TestCase):
    def test_ecma_row_is_seeded_with_full_vocabulary(self):
        # The 0011 data migration syncs ECMA_CATEGORY_VOCAB into the ecma
        # Source row; the test DB runs every migration, so head state must
        # already carry it (same approach as MoRVocabTests).
        ecma = Source.objects.get(slug="ecma")
        self.assertEqual(ecma.category_vocab, list(ECMA_CATEGORY_VOCAB))
