"""MoR connector: JSON API discovery, category mapping, mojibake handling."""

import json
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase
from documents.connectors import get_connectors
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

    def _patch_fetch(self, extra_failures=None):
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

    def test_gazette_dates_mapped(self):
        patcher, _ = self._patch_fetch()
        with patcher:
            items = [i for i in self.connector.discover() if i.category == "Gazette"]
        dated = [i for i in items if i.upload_year]
        self.assertTrue(dated)
        self.assertEqual(dated[0].upload_year, 2026)

    def test_mojibake_urls_percent_encoded(self):
        patcher, _ = self._patch_fetch()
        with patcher:
            items = list(self.connector.discover())
        for item in items:
            self.assertNotRegex(item.source_url, r"[^\x20-\x7E]")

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

    def test_registry_has_mor(self):
        connectors = get_connectors("mor")
        self.assertIsInstance(connectors[0], MoRConnector)
