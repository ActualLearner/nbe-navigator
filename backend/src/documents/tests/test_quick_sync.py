"""Cheap hourly sync: quick discovery, fetch backoff, auto mode, fail-fast."""

from dataclasses import replace
from datetime import timedelta
from unittest.mock import AsyncMock, patch

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from core.llm import LLMUnavailableError, ProviderAuthError, is_auth_error
from documents.connectors.nbe import NbePdfConnector
from documents.models import Document, HarvestRun
from documents.services import etl
from documents.services.pdf_harvester import HarvestSummary
from documents.tests.factories import create_document, source
from documents.tests.test_etl import _DiscoveringConnector, _item
from documents.tests.test_harvester import (
    _DirectivesConnector,
    _FakePagedSession,
    _pdf_anchor,
)

BASE = "https://nbe.gov.et/uploads/2025/01"
LISTING = "https://nbe.gov.et/mandates/directives/"


class QuickDiscoveryTests(TestCase):
    def setUp(self):
        patcher = patch("documents.connectors.base.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.pages = {
            1: _pdf_anchor(f"{BASE}/new.pdf", "New")
            + _pdf_anchor(f"{BASE}/a.pdf", "A"),
            2: _pdf_anchor(f"{BASE}/b.pdf", "B") + _pdf_anchor(f"{BASE}/c.pdf", "C"),
            3: _pdf_anchor(f"{BASE}/d.pdf", "D"),
        }

    def _discover(self, *, quick: bool, known: set[str]):
        session = _FakePagedSession(self.pages)
        connector = _DirectivesConnector(session=session)
        connector.prepare(quick=quick, known_urls=known)
        return [i.source_url for i in connector.discover()], session.requested

    def test_quick_stops_at_first_fully_known_page(self):
        known = {f"{BASE}/{n}.pdf" for n in "abcd"}
        urls, requested = self._discover(quick=True, known=known)
        # Page 1 has one new document, page 2 is fully known: stop there.
        self.assertEqual(len(requested), 2)
        self.assertIn(f"{BASE}/new.pdf", urls)
        self.assertNotIn(f"{BASE}/d.pdf", urls)

    def test_full_walks_every_page_regardless_of_knowledge(self):
        known = {f"{BASE}/{n}.pdf" for n in "abcd"}
        urls, requested = self._discover(quick=False, known=known)
        self.assertEqual(len(requested), 4)  # pages 1-3 plus the empty terminator
        self.assertEqual(len(urls), 5)

    def test_files_linked_on_the_banks_dead_host_are_read_from_its_own(self):
        dead = "https://ebn.unravelplc.com/uploads/2025/01"
        self.pages = {
            1: _pdf_anchor(f"{dead}/a.pdf", "A") + _pdf_anchor(f"{BASE}/a.pdf", "A"),
            2: _pdf_anchor(f"{dead}/b.pdf", "B"),
        }
        with patch.object(
            _DirectivesConnector, "moved_hosts", NbePdfConnector.moved_hosts
        ):
            urls, _ = self._discover(quick=False, known=set())
            self.assertEqual(urls, [f"{BASE}/a.pdf", f"{BASE}/b.pdf"])
            # Known under the live address, so the hourly run stops at page 1.
            _, requested = self._discover(quick=True, known={f"{BASE}/a.pdf"})
            self.assertEqual(len(requested), 1)

    def test_quick_skips_known_detail_pages(self):
        detail_known = "https://nbe.gov.et/files/known-directive/"
        detail_new = "https://nbe.gov.et/files/new-directive/"
        pages = {1: _pdf_anchor(detail_known, "Known") + _pdf_anchor(detail_new, "New")}
        fetched = []

        def fake_detail(url, text, category, **kwargs):
            fetched.append(url)
            return None

        session = _FakePagedSession(pages)
        connector = _DirectivesConnector(session=session)
        connector.prepare(quick=True, known_urls={detail_known})
        with patch("documents.connectors.base.pdf_from_detail_page", fake_detail):
            list(connector.discover())
        self.assertEqual(fetched, [detail_new])


class FetchBackoffTests(TestCase):
    def test_schedule_doubles_and_caps_at_a_week(self):
        self.assertEqual(etl.fetch_backoff(1), timedelta(hours=1))
        self.assertEqual(etl.fetch_backoff(2), timedelta(hours=2))
        self.assertEqual(etl.fetch_backoff(4), timedelta(hours=8))
        self.assertEqual(etl.fetch_backoff(30), timedelta(days=7))

    @patch("documents.services.etl.time.sleep")
    @patch("documents.services.etl.download_pdf_to_file", side_effect=OSError("404"))
    def test_dead_link_waits_out_its_backoff(self, download, _sleep):
        dead = create_document(
            filename="dead.pdf",
            source_url=f"{BASE}/dead.pdf",
            extracted_markdown=None,
        )
        connector = _DiscoveringConnector([_item(dead.source_url)])

        etl.harvest_source(connector)
        dead.refresh_from_db()
        self.assertEqual(dead.fetch_failures, 1)
        self.assertGreater(dead.next_fetch_at, timezone.now() + timedelta(minutes=59))

        summary = etl.harvest_source(connector)
        self.assertEqual(download.call_count, 1)  # second run did not retry
        self.assertEqual(summary.backed_off, 1)

        Document.objects.filter(pk=dead.pk).update(
            next_fetch_at=timezone.now() - timedelta(seconds=1)
        )
        etl.harvest_source(connector)
        dead.refresh_from_db()
        self.assertEqual(download.call_count, 2)
        self.assertEqual(dead.fetch_failures, 2)

    @patch("documents.services.etl.time.sleep")
    @patch("documents.services.etl.download_pdf_to_file")
    def test_success_clears_the_backoff(self, download, _sleep):
        doc = create_document(
            filename="flaky.pdf",
            source_url=f"{BASE}/flaky.pdf",
            extracted_markdown=None,
            fetch_failures=3,
            next_fetch_at=timezone.now() - timedelta(seconds=1),
        )
        download.return_value = etl.Path("/nonexistent.pdf")
        with patch.object(etl, "extract_pdf_to_text", return_value="# Text"):
            etl.harvest_source(_DiscoveringConnector([_item(doc.source_url)]))
        doc.refresh_from_db()
        self.assertEqual((doc.fetch_failures, doc.next_fetch_at), (0, None))

    @patch("documents.services.etl.time.sleep")
    @patch("documents.services.etl.download_pdf_to_file")
    def test_a_file_that_left_the_listing_unread_is_still_fetched(
        self, download, _sleep
    ):
        def doc(name, **fields):
            url = f"{BASE}/{name}.pdf"
            fields = {"extracted_markdown": None} | fields
            return create_document(filename=f"{name}.pdf", source_url=url, **fields)

        unread = doc("unread")
        doc("scan", extracted_markdown="")
        doc("waiting", next_fetch_at=timezone.now() + timedelta(hours=1))
        doc("copy", doc_kind=Document.DocKind.DUPLICATE)
        doc("elsewhere", source=source("esx"))
        download.return_value = etl.Path("/nonexistent.pdf")

        with patch.object(etl, "extract_pdf_to_text", return_value="# Text"):
            summary = etl.harvest_source(_DiscoveringConnector([]))

        self.assertEqual([c.args[0] for c in download.mock_calls], [unread.source_url])
        self.assertEqual((summary.extracted, summary.pdf_links_found), (1, 0))
        unread.refresh_from_db()
        self.assertEqual(unread.extracted_markdown, "# Text")

    @patch("documents.services.etl.harvest_html_page")
    def test_quick_harvest_skips_html_pages(self, harvest_html):
        item = replace(
            _item("https://nbe.gov.et/about/"), doc_kind=Document.DocKind.HTML_PAGE
        )
        etl.harvest_source(_DiscoveringConnector([item]), quick=True)
        harvest_html.assert_not_called()


class SyncModeTests(TestCase):
    def setUp(self):
        self.nbe = source("nbe")
        self.harvest = patch(
            "documents.services.etl.harvest_source", return_value=HarvestSummary()
        ).start()
        patch(
            "documents.services.etl.embed_pending_documents", return_value=(0, 0)
        ).start()
        patch(
            "documents.services.etl.summarize_pending_documents", return_value=(0, 0)
        ).start()
        self.addCleanup(patch.stopall)

    def _sync(self, *args):
        call_command("sync_docs", "--source", "nbe", "--stage", "harvest", *args)
        return HarvestRun.objects.order_by("-pk").first()

    def test_scheduler_runs_full_first_then_quick_within_a_day(self):
        first = self._sync("--trigger", "scheduler")
        second = self._sync("--trigger", "scheduler")
        self.assertEqual((first.mode, second.mode), ("full", "quick"))
        self.assertTrue(self.harvest.call_args_list[-1].kwargs["quick"])

    def test_scheduler_goes_full_again_after_24_hours(self):
        self._sync("--trigger", "scheduler")
        HarvestRun.objects.update(finished_at=timezone.now() - timedelta(hours=25))
        self.assertEqual(self._sync("--trigger", "scheduler").mode, "full")

    def test_running_another_stage_does_not_postpone_the_full_sync(self):
        call_command("sync_docs", "--source", "nbe", "--stage", "ocr")
        self.assertEqual(self._sync("--trigger", "scheduler").mode, "full")

    def test_cli_defaults_to_full_and_mode_can_be_forced(self):
        self.assertEqual(self._sync().mode, "full")
        self.assertEqual(self._sync("--mode", "quick").mode, "quick")

    @patch(
        "alerts.services.delivery.process_alert_deliveries", return_value={"sent": 0}
    )
    def test_alerts_stage_runs_after_sync_and_never_fails_it(self, deliver):
        call_command("sync_docs", "--source", "nbe", "--stage", "alerts")
        deliver.assert_called_once()
        deliver.side_effect = RuntimeError("smtp down")
        call_command("sync_docs", "--source", "nbe", "--stage", "alerts")  # no raise


class SummarizerFailFastTests(TestCase):
    def test_rejected_key_stops_the_pass_after_one_call(self):
        for n in range(3):
            create_document(
                filename=f"{n}.pdf",
                source_url=f"{BASE}/{n}.pdf",
                extracted_markdown="Long enough directive text. " * 40,
            )
        generate = AsyncMock(side_effect=ProviderAuthError("401 invalid api key"))
        with patch("documents.services.summarizer.generate_summary", generate):
            ok, errors = etl.summarize_pending_documents()
        self.assertEqual((ok, errors, generate.await_count), (0, 1, 1))

    def test_no_available_provider_stops_the_pass(self):
        for n in range(3):
            create_document(
                filename=f"{n}.pdf",
                source_url=f"{BASE}/{n}.pdf",
                extracted_markdown="Long enough directive text. " * 40,
            )
        failing = AsyncMock(side_effect=LLMUnavailableError("all rate limited"))
        with patch("documents.services.summarizer._get_summarizer_client") as client:
            client.return_value.ainvoke = failing
            ok, errors = etl.summarize_pending_documents()
        self.assertEqual((ok, errors, failing.await_count), (0, 1, 1))

    def test_passes_never_hold_a_server_side_cursor(self):
        # A break out of .iterator() left the cursor for the GC to close
        # mid-query on the same connection, deadlocking psycopg.
        create_document(
            filename="x.pdf",
            source_url=f"{BASE}/x.pdf",
            extracted_markdown="Long enough directive text. " * 40,
        )
        with (
            patch(
                "django.db.models.query.QuerySet.iterator", side_effect=AssertionError
            ),
            patch(
                "documents.services.summarizer.generate_summary",
                AsyncMock(return_value="S"),
            ),
            patch("documents.services.etl.embed_document", AsyncMock(return_value=1)),
        ):
            self.assertEqual(etl.summarize_pending_documents(), (1, 0))
            self.assertEqual(etl.embed_pending_documents(), (1, 0))

    def test_auth_error_detection(self):
        class SdkError(Exception):
            status_code = 401

        self.assertTrue(is_auth_error(SdkError("Unauthorized")))
        self.assertTrue(is_auth_error(Exception("Error code: 401 - invalid_api_key")))
        self.assertFalse(is_auth_error(Exception("429 rate limited")))
