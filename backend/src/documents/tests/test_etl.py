from pathlib import Path
from tempfile import NamedTemporaryFile
from unittest.mock import patch

from asgiref.sync import async_to_sync
from django.test import TestCase, TransactionTestCase

from documents.connectors.base import DiscoveredItem
from documents.connectors.nbe import NbePdfConnector
from documents.services import etl
from documents.tests.factories import create_document, source
from documents.tests.test_language_filter import (
    ALL_AMHARIC_MARKDOWN,
    BILINGUAL_MARKDOWN,
    has_ethiopic,
)


class _DiscoveringConnector(NbePdfConnector):
    """NBE-shaped connector whose discover() yields canned items."""

    def __init__(self, items, **kwargs):
        super().__init__(**kwargs)
        self.items = items
        self.pages_visited = 1

    def discover(self):
        return iter(self.items)


def _item(url: str, title: str = "Seed") -> DiscoveredItem:
    return DiscoveredItem(
        source_url=url,
        title=title,
        category="Test",
        source_page="https://nbe.gov.et/mandates/directives/",
        upload_year=None,
        upload_month=None,
    )


class HarvestSourceTests(TestCase):
    @patch("documents.services.etl.time.sleep")
    @patch("documents.services.etl.download_pdf_to_file")
    def test_harvest_source_persists_markdown(
        self, mock_download_pdf_to_file, mock_sleep
    ):
        nbe = source("nbe")
        discovered = _item("https://example.com/seed.pdf")

        temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
        pdf_path = Path(temp_file.name)
        temp_file.close()

        mock_download_pdf_to_file.return_value = pdf_path

        real_extract = etl.extract_pdf_to_text
        etl.extract_pdf_to_text = lambda path, title=None: "# extracted markdown"

        try:
            summary = etl.harvest_source(_DiscoveringConnector([discovered]))
            self.assertEqual(summary.pages_visited, 1)

            document = nbe.documents.get(source_url=discovered.source_url)
            self.assertEqual(document.extracted_markdown, "# extracted markdown")
            self.assertFalse(pdf_path.exists())
            mock_download_pdf_to_file.assert_called_once()
        finally:
            etl.extract_pdf_to_text = real_extract

    @patch("documents.services.etl.time.sleep")
    def test_harvest_source_skips_embedded_and_already_extracted(self, mock_sleep):
        nbe = source("nbe")
        embedded_url = "https://example.com/embedded.pdf"
        extracted_url = "https://example.com/extracted.pdf"
        create_document(
            filename="embedded.pdf",
            title="Embedded",
            source_url=embedded_url,
            source=nbe,
            embedded=True,
        )
        create_document(
            filename="extracted.pdf",
            title="Extracted",
            source_url=extracted_url,
            source=nbe,
            embedded=False,
            extracted_markdown="# done",
        )

        connector = _DiscoveringConnector([_item(embedded_url), _item(extracted_url)])
        summary = etl.harvest_source(connector)

        self.assertEqual(summary.pdf_links_found, 2)
        self.assertEqual(summary.documents_created, 0)
        self.assertEqual(summary.duplicates_skipped, 2)
        self.assertEqual(summary.errors, [])

    @patch("documents.services.etl.time.sleep")
    @patch("documents.services.etl.download_pdf_to_file")
    def test_harvest_source_collects_download_errors(
        self, mock_download_pdf_to_file, mock_sleep
    ):
        import requests

        mock_download_pdf_to_file.side_effect = requests.RequestException("boom")

        connector = _DiscoveringConnector([_item("https://example.com/broken.pdf")])
        summary = etl.harvest_source(connector)

        self.assertEqual(summary.documents_created, 1)
        self.assertEqual(len(summary.errors), 1)
        self.assertIn("boom", summary.errors[0])

    @patch("documents.services.etl.time.sleep")
    def test_harvest_source_reregistering_existing_corpus_creates_nothing(
        self, mock_sleep
    ):
        """Idempotency proof: re-running harvest registers zero new documents."""
        nbe = source("nbe")
        urls = [
            "https://example.com/a.pdf",
            "https://example.com/b.pdf",
            "https://example.com/c.pdf",
        ]
        create_document(
            filename="a.pdf",
            title="A",
            source_url=urls[0],
            source=nbe,
            embedded=True,
        )
        create_document(
            filename="b.pdf",
            title="B",
            source_url=urls[1],
            source=nbe,
            embedded=False,
            extracted_markdown="# extracted",
        )
        create_document(
            filename="c.pdf",
            title="C",
            source_url=urls[2],
            source=nbe,
            embedded=True,
        )

        connector = _DiscoveringConnector([_item(url) for url in urls])
        summary = etl.harvest_source(connector)

        self.assertEqual(summary.documents_created, 0)
        self.assertEqual(summary.duplicates_skipped, 3)
        self.assertEqual(nbe.documents.count(), 3)


class HtmlPageHarvestTests(TestCase):
    """HTML pages flow through harvest_source with hash short-circuit (#70)."""

    PAGE_URL = "https://nbe.gov.et/about-us/our-history/"
    PAGE_HTML = (
        "<html><body><main><h1>History</h1><p>Modern banking in Ethiopia was "
        "first introduced in 1906 when the Bank of Abyssinia opened its doors "
        "in Addis Ababa, and the State Bank of Ethiopia followed decades later "
        "before the National Bank of Ethiopia was established in 1963.</p>"
        "</main></body></html>"
    )

    def _html_item(self) -> DiscoveredItem:
        return DiscoveredItem(
            source_url=self.PAGE_URL,
            title="History",
            category="About",
            source_page=self.PAGE_URL,
            upload_year=None,
            upload_month=None,
            doc_kind="html_page",
        )

    class _HtmlSession:
        def __init__(self, pages):
            self.pages = pages

        def get(self, url, timeout=None, **kwargs):
            class _Resp:
                text = self.pages[url]

                def raise_for_status(self):
                    return None

            return _Resp()

    @patch("documents.services.etl.build_requests_session")
    def test_harvest_source_registers_and_extracts_html_page(self, mock_build_session):
        mock_build_session.return_value = self._HtmlSession(
            {self.PAGE_URL: self.PAGE_HTML}
        )
        nbe = source("nbe")

        summary = etl.harvest_source(_DiscoveringConnector([self._html_item()]))

        self.assertEqual(summary.pdf_links_found, 1)
        self.assertEqual(summary.documents_created, 1)
        self.assertEqual(summary.extracted, 1)
        document = nbe.documents.get(source_url=self.PAGE_URL)
        self.assertEqual(document.doc_kind, "html_page")
        self.assertIn("Bank of Abyssinia", document.extracted_markdown)
        self.assertIsNotNone(document.content_hash)

    @patch("documents.services.etl.build_requests_session")
    def test_unchanged_html_page_short_circuits(self, mock_build_session):
        session = self._HtmlSession({self.PAGE_URL: self.PAGE_HTML})
        mock_build_session.return_value = session
        source("nbe")

        etl.harvest_source(_DiscoveringConnector([self._html_item()]))
        doc = source("nbe").documents.get(source_url=self.PAGE_URL)
        doc.embedded = True
        doc.save(update_fields=["embedded"])

        summary = etl.harvest_source(_DiscoveringConnector([self._html_item()]))

        self.assertEqual(summary.extracted, 0)
        self.assertEqual(summary.duplicates_skipped, 1)
        doc.refresh_from_db()
        # Hash short-circuit: no re-embed queued.
        self.assertTrue(doc.embedded)

    @patch("documents.services.etl.build_requests_session")
    def test_changed_html_page_is_reextracted(self, mock_build_session):
        session = self._HtmlSession({self.PAGE_URL: self.PAGE_HTML})
        mock_build_session.return_value = session
        source("nbe")

        etl.harvest_source(_DiscoveringConnector([self._html_item()]))
        old_hash = source("nbe").documents.get(source_url=self.PAGE_URL).content_hash

        revised = self.PAGE_HTML.replace("established in 1963", "founded in 1963")
        mock_build_session.return_value = self._HtmlSession({self.PAGE_URL: revised})
        summary = etl.harvest_source(_DiscoveringConnector([self._html_item()]))

        self.assertEqual(summary.extracted, 1)
        doc = source("nbe").documents.get(source_url=self.PAGE_URL)
        self.assertNotEqual(doc.content_hash, old_hash)
        self.assertIn("founded in 1963", doc.extracted_markdown)
        # Re-embedded on the next embed pass.
        self.assertFalse(doc.embedded)

    @patch("documents.services.etl.build_requests_session")
    def test_broken_html_page_records_error_without_aborting(self, mock_build_session):
        import requests as requests_lib

        class _BrokenSession:
            def get(self, url, timeout=None, **kwargs):
                raise requests_lib.RequestException("boom")

        mock_build_session.return_value = _BrokenSession()
        nbe = source("nbe")

        summary = etl.harvest_source(_DiscoveringConnector([self._html_item()]))

        self.assertEqual(summary.extracted, 0)
        self.assertEqual(len(summary.errors), 1)
        self.assertIn("boom", summary.errors[0])
        # Registration still happened; extraction retries next run.
        self.assertEqual(nbe.documents.count(), 1)


class EmbedPendingConcurrencyTests(TransactionTestCase):
    def setUp(self):
        # The migration tests deliberately leave historical schemas behind.
        # These cross-thread tests use live models and committed rows.
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor

        executor = MigrationExecutor(connection)
        targets = executor.loader.graph.leaf_nodes()
        # Re-run source seeding as well: TransactionTestCase flushes those
        # rows and later vocabulary migrations require them to exist.
        executor.migrate([("documents", "0004_document_publication_date")])
        MigrationExecutor(connection).migrate(targets)

    @patch("documents.services.etl.embed_document")
    def test_overlapping_embed_pass_does_not_duplicate_work(self, mock_embed):
        document = create_document(extracted_markdown="# content", embedded=False)
        overlapping_results = []

        class AppendOnlyAdapter:
            # Real embed_document runs its delete/append upsert against this
            # isolated store, including the race window before first insert.
            def __init__(self):
                self.chunks = []

            async def adelete_by_source_url(self, source_url):
                self.chunks = []

            async def aadd_documents(self, chunks):
                import asyncio

                from django.db import connections

                def overlapping_pass():
                    try:
                        return etl.embed_pending_documents()
                    finally:
                        connections.close_all()

                if not overlapping_results:
                    overlapping_results.append("in progress")
                    result = await asyncio.to_thread(overlapping_pass)
                    overlapping_results.append(result)
                self.chunks.extend(chunks)

        from documents.services.embedder import embed_document

        adapter = AppendOnlyAdapter()

        async def _fake_embed(doc, markdown_text, **kwargs):
            from asgiref.sync import sync_to_async
            from django.db import connections

            try:
                return await embed_document(doc, markdown_text, adapter=adapter)
            finally:
                await sync_to_async(connections.close_all)()

        mock_embed.side_effect = _fake_embed

        self.assertEqual(etl.embed_pending_documents(), (1, 0))
        self.assertEqual(overlapping_results, ["in progress", (0, 0)])
        self.assertEqual(mock_embed.call_count, 1)
        self.assertEqual(len(adapter.chunks), 1)
        document.refresh_from_db()
        self.assertTrue(document.embedded)

    @patch("documents.services.etl.embed_document")
    def test_failed_embed_pass_releases_lock_for_retry(self, mock_embed):
        create_document(extracted_markdown="# content", embedded=False)
        mock_embed.side_effect = RuntimeError("provider unavailable")

        self.assertEqual(etl.embed_pending_documents(), (0, 1))

        async def _fake_embed(doc, markdown_text, **kwargs):
            return 1

        mock_embed.side_effect = _fake_embed
        self.assertEqual(etl.embed_pending_documents(), (1, 0))


class EmbedPendingDocumentsTests(TestCase):
    @patch("documents.services.etl.embed_document")
    def test_embed_pending_documents_can_scope_to_one_source(self, mock_embed_document):
        async def _fake_embed(document, markdown_text, **kwargs):
            return 1

        mock_embed_document.side_effect = _fake_embed

        nbe = source("nbe")
        esx = source("esx")
        create_document(
            filename="nbe.pdf",
            title="NBE",
            source_url="https://nbe.gov.et/files/nbe.pdf",
            source=nbe,
            embedded=False,
            extracted_markdown="# content",
        )
        create_document(
            filename="esx.pdf",
            title="ESX",
            source_url="https://esx.et/files/esx.pdf",
            source=esx,
            embedded=False,
            extracted_markdown="# content",
        )

        embed_ok, embed_err = etl.embed_pending_documents(source=nbe)

        self.assertEqual((embed_ok, embed_err), (1, 0))
        nbe_doc = nbe.documents.get(filename="nbe.pdf")
        esx_doc = esx.documents.get(filename="esx.pdf")
        self.assertTrue(nbe_doc.embedded)
        self.assertFalse(esx_doc.embedded)

    @patch("documents.services.etl.embed_document")
    def test_embed_pending_documents_marks_document_embedded(self, mock_embed_document):
        async def _fake_embed(document, markdown_text, **kwargs):
            return 3

        mock_embed_document.side_effect = _fake_embed

        doc = create_document(
            filename="doc.pdf",
            title="Doc",
            source_url="https://example.com/doc.pdf",
            embedded=False,
            extracted_markdown="# content",
        )

        embed_ok, embed_err = etl.embed_pending_documents()

        self.assertEqual(embed_ok, 1)
        self.assertEqual(embed_err, 0)

        doc.refresh_from_db()
        self.assertTrue(doc.embedded)


class SummarizePendingTests(TestCase):
    @patch("documents.services.summarizer.generate_summary")
    def test_summarize_pending_documents_updates_summary(self, mock_generate_summary):
        async def _fake_summary(markdown_text):
            return "Short summary"

        mock_generate_summary.side_effect = _fake_summary

        doc = create_document(
            filename="summary.pdf",
            title="Summary",
            source_url="https://example.com/summary.pdf",
            embedded=True,
            extracted_markdown="# content\n\n" + "Body text. " * 30,
            summary=None,
        )

        summary_ok, summary_err = etl.summarize_pending_documents()

        self.assertEqual(summary_ok, 1)
        self.assertEqual(summary_err, 0)

        doc.refresh_from_db()
        self.assertEqual(doc.summary, "Short summary")

    @patch("documents.services.summarizer.generate_summary")
    def test_summarize_pending_documents_counts_errors(self, mock_generate_summary):
        async def _failing_summary(markdown_text):
            raise RuntimeError("boom")

        mock_generate_summary.side_effect = _failing_summary

        create_document(
            filename="summary-error.pdf",
            title="Summary Error",
            source_url="https://example.com/summary-error.pdf",
            embedded=True,
            extracted_markdown="# content\n\n" + "Body text. " * 30,
            summary=None,
        )

        summary_ok, summary_err = etl.summarize_pending_documents()

        self.assertEqual(summary_ok, 0)
        self.assertEqual(summary_err, 1)


class SummarizerThresholdTests(TestCase):
    def test_short_markdown_skips_llm_and_returns_none(self):
        # Short documents must not produce a fake "summary" string — storing
        # the fallback as a real summary polluted the UI and the has_summary
        # facet. generate_summary now returns None below the threshold.
        from documents.services.summarizer import generate_summary

        short_markdown = "This is a very short document."
        summary = async_to_sync(generate_summary)(short_markdown)
        self.assertIsNone(summary)

    def test_short_document_is_marked_done_with_empty_summary(self):
        # The ETL queue must not retry permanently-short documents forever:
        # they get summary="" (rendered as "no summary") and leave the queue.
        doc = create_document(
            filename="tiny.pdf",
            title="Tiny",
            source_url="https://example.com/tiny.pdf",
            embedded=True,
            extracted_markdown="too short",
            summary=None,
        )

        summary_ok, summary_err = etl.summarize_pending_documents()

        self.assertEqual((summary_ok, summary_err), (0, 0))
        doc.refresh_from_db()
        self.assertEqual(doc.summary, "")


class EnglishOnlyExtractionTests(TestCase):
    """English-only extraction at the persist seam (#69, D4/D5)."""

    def _harvest(self, extracted_markdown):
        nbe = source("nbe")
        discovered = _item("https://example.com/bilingual.pdf")

        temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
        pdf_path = Path(temp_file.name)
        temp_file.close()

        with (
            patch("documents.services.etl.time.sleep"),
            patch(
                "documents.services.etl.download_pdf_to_file",
                return_value=pdf_path,
            ),
            patch.object(etl, "extract_pdf_to_text", return_value=extracted_markdown),
        ):
            summary = etl.harvest_source(_DiscoveringConnector([discovered]))

        document = nbe.documents.get(source_url=discovered.source_url)
        return document, summary

    def test_bilingual_extraction_stores_english_only(self):
        document, summary = self._harvest(BILINGUAL_MARKDOWN)

        self.assertFalse(has_ethiopic(document.extracted_markdown))
        self.assertIn("National Bank of Ethiopia", document.extracted_markdown)
        self.assertIn("prescribed ratio", document.extracted_markdown)
        # Bilingual but under the 90% threshold — still English-extracted.
        self.assertTrue(document.english_extracted)
        self.assertEqual(summary.non_english, 0)

    def test_all_amharic_document_is_flagged_and_surfaced(self):
        document, summary = self._harvest(ALL_AMHARIC_MARKDOWN)

        self.assertFalse(document.english_extracted)
        self.assertFalse(has_ethiopic(document.extracted_markdown))
        self.assertEqual(summary.non_english, 1)

    def test_flagged_document_is_not_queued_for_embedding(self):
        create_document(
            filename="amharic.pdf",
            title="Amharic",
            source_url="https://example.com/flagged-amharic.pdf",
            embedded=False,
            english_extracted=False,
            extracted_markdown="## Page 1",
        )

        with patch.object(etl, "embed_document") as mock_embed_document:
            embed_ok, embed_err = etl.embed_pending_documents()

        self.assertEqual((embed_ok, embed_err), (0, 0))
        mock_embed_document.assert_not_called()

    def test_english_document_passes_through_byte_identical(self):
        markdown = "\n\n".join(
            [
                "# Reserve Requirement Directive",
                "## Page 1",
                "Every bank shall hold reserves with the Bank.",
                "Issued December 31, 2025.",
            ]
        )

        document, summary = self._harvest(markdown)

        self.assertEqual(document.extracted_markdown, markdown)
        self.assertTrue(document.english_extracted)
        self.assertEqual(summary.non_english, 0)

    def test_non_english_document_is_excluded_from_embedding(self):
        create_document(
            filename="amharic.pdf",
            title="Amharic",
            source_url="https://example.com/amharic.pdf",
            embedded=False,
            english_extracted=False,
            extracted_markdown="# still has text",
        )
        create_document(
            filename="english.pdf",
            title="English",
            source_url="https://example.com/english.pdf",
            embedded=False,
            english_extracted=True,
            extracted_markdown="# content",
        )

        with patch.object(etl, "embed_document") as mock_embed_document:

            async def _fake_embed(document, markdown_text, **kwargs):
                return 2

            mock_embed_document.side_effect = _fake_embed
            embed_ok, embed_err = etl.embed_pending_documents()

        self.assertEqual((embed_ok, embed_err), (1, 0))
