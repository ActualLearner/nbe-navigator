"""MoR connector: JSON API discovery, category mapping, mojibake handling."""

import json
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase

from documents.connectors import DiscoveredItem, get_connectors
from documents.connectors.mor import MOR_CATEGORY_VOCAB, MoRConnector

FIXTURES = Path(__file__).parent / "fixtures" / "mor"


def _fixture(name):
    return json.loads((FIXTURES / f"{name}.json").read_text())


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class MoRDiscoveryTests(TestCase):
    def setUp(self):
        self.connector = MoRConnector()
        self.payloads = {
            name: _fixture(name)
            for name in (
                "domestic-proclamations",
                "domestic-directives",
                "domestic-regulations",
                "custom-directives",
                "recent-custom-proclamations-regulations",
                "forms",
                "news-papers",
                "magazines",
                "brochures",
                "reports",
                "plans",
            )
        }

    def _patch_fetch(self):
        payloads = dict(self.payloads)
        failures = {}

        def fake_fetch(self, seed):
            if seed.path in failures:
                raise failures[seed.path]
            return payloads[seed.path]

        return patch.object(MoRConnector, "fetch_items", fake_fetch), failures

    def test_discovery_maps_all_endpoints(self):
        patcher, _ = self._patch_fetch()
        with patcher:
            items = list(self.connector.discover())

        categories = {i.category for i in items}
        self.assertIn("Sharing of Revenue Proclamation", categories)
        self.assertIn("Cash Register Machine Directives", categories)
        self.assertIn("Tax Identification Number Forms", categories)
        self.assertIn("Income Tax  Directives", categories)
        self.assertIn("Gazette", categories)

    def test_item_fields_mapped(self):
        patcher, _ = self._patch_fetch()
        with patcher:
            items = list(self.connector.discover())

        by_url = {i.source_url: i for i in items}
        directive = next(i for u, i in by_url.items() if "DomesticDirectives" in u)
        self.assertIn("No. 17", directive.title)
        self.assertTrue(directive.source_url.startswith("https://www.mor.gov.et/"))

    def test_category_from_eng_name(self):
        patcher, _ = self._patch_fetch()
        with patcher:
            items = list(self.connector.discover())
        directives = [
            i for i in items if i.category == "Cash Register Machine Directives"
        ]
        self.assertTrue(directives)

    def test_a_newspaper_is_named_by_its_issue_and_has_no_date(self):
        """The ministry gives every issue one title and its upload day as its date."""
        paper = {"title": "ጋዜጣ", "printedDate": "2026-05-22"}
        folder = "https://www.mor.gov.et/NewsPapers"
        cases = [
            ("201/2019", "1-2-pdf-issue_201 (3).pdf", "ጋዜጣ (No. 201, 2019 E.C.)"),
            # Typing mistakes, real ones: the number, then the year.
            ("207/2010", "1-2-pdf-no 107  2010.pdf", "ጋዜጣ (No. 107, 2010 E.C.)"),
            ("54/5005", "1-2-pdf-no 54 2005.pdf", "ጋዜጣ (No. 54, 2005 E.C.)"),
            ("128/20012", "1-2-pdf-128.pdf", "ጋዜጣ (No. 128)"),
            ("199/2019", "1-2-pdf-latest.pdf", "ጋዜጣ (No. 199, 2019 E.C.)"),
            (None, "1-2-pdf-latest.pdf", "ጋዜጣ"),
        ]
        self.payloads["news-papers"] = [
            {**paper, "description": description, "pdfFile": f"{folder}/{name}"}
            for description, name, _ in cases
        ]
        patcher, _ = self._patch_fetch()
        with patcher:
            items = [i for i in self.connector.discover() if i.category == "Gazette"]

        self.assertEqual([i.title for i in items], [title for *_, title in cases])
        self.assertEqual(
            {(i.upload_year, i.upload_month) for i in items}, {(None,) * 2}
        )

    def test_mojibake_urls_stored_raw_then_encoded_for_download(self):
        # Registration stores the raw (site-issued) URL — it is the dedupe
        # key and the citation target. Encoding happens at download time.
        patcher, _ = self._patch_fetch()
        with patcher:
            items = list(self.connector.discover())
        mojibake = [i for i in items if any(ord(c) > 127 for c in i.source_url)]
        self.assertTrue(mojibake)

        from documents.services.pdf_harvester import encode_file_url

        encoded = encode_file_url(mojibake[0].source_url)
        self.assertFalse(any(ord(c) > 127 for c in encoded))
        self.assertEqual(encode_file_url(encoded), encoded)  # idempotent

    def test_base64_guard_skips_item(self):
        payloads = dict(self.payloads)
        procs = list(payloads["domestic-proclamations"])
        procs[0] = {**procs[0], "pdfFile": "data:application/pdf;base64,JVBERi0xLjQ="}
        payloads["domestic-proclamations"] = procs

        def fake_fetch(self, seed):
            return payloads[seed.path]

        with patch.object(MoRConnector, "fetch_items", fake_fetch):
            items = list(self.connector.discover())
        skipped = procs[0]["pdfFile"]
        self.assertFalse(any(i.source_url == skipped for i in items))

    def test_broken_endpoint_does_not_kill_harvest(self):
        patcher, failures = self._patch_fetch()
        import requests

        failures["magazines"] = requests.RequestException("500 boom")
        with patcher:
            items = list(self.connector.discover())
        self.assertTrue(items)
        self.assertTrue(any("magazines" in e for e in self.connector.errors))


class MoRVocabTests(TestCase):
    def test_vocab_seeded_in_migration(self):
        from documents.models import Source

        vocab = Source.objects.get(slug="mor").category_vocab
        names = {entry["name"] for entry in vocab}
        self.assertIn("Gazette", names)
        self.assertIn("Domestic Directives", names)
        self.assertEqual(len(vocab), len(MOR_CATEGORY_VOCAB))

    def test_fetches_from_website_api(self):
        # #262: /api/* has answered "Cannot GET" (404) since 2026-11-09; the
        # rebuilt site serves the same endpoints under /website-api.
        connector = MoRConnector()
        seed = connector.api_seeds[0]
        with patch.object(
            connector.session, "get", return_value=FakeResponse([])
        ) as get:
            connector.fetch_items(seed)

        (url,), _ = get.call_args
        self.assertEqual(
            url, "https://www.mor.gov.et/website-api/domestic-proclamations"
        )

    def test_registry_has_mor(self):
        connectors = get_connectors("mor")
        self.assertIsInstance(connectors[0], MoRConnector)


class LongMetadataTests(TestCase):
    """MoR's percent-encoded mojibake basenames can exceed varchar(255);
    registration must truncate display metadata instead of failing."""

    def test_register_truncates_long_filename(self):
        from documents.services.pdf_harvester import register_document
        from documents.tests.factories import source

        long_name = "á" * 300 + ".pdf"
        item = DiscoveredItem(
            source_url=f"https://www.mor.gov.et/DomesticDirectives/{long_name}",
            title="ረጅሙ ርዕስ " * 60,
            category="Domestic Directives",
            source_page="https://www.mor.gov.et/website-api/domestic-directives",
            upload_year=None,
            upload_month=None,
        )
        document, created = register_document(item, source=source("mor"))
        self.assertTrue(created)
        self.assertLessEqual(len(document.filename), 255)
        self.assertLessEqual(len(document.title), 255)
