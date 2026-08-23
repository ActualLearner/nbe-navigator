from pathlib import Path
from tempfile import NamedTemporaryFile
from unittest.mock import patch

from asgiref.sync import async_to_sync
from django.test import TestCase
from documents.connectors.base import DiscoveredItem
from documents.connectors.nbe import NbePdfConnector
from documents.services import etl
from documents.tests.factories import create_document, source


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


class EmbedPendingDocumentsTests(TestCase):
    @patch("documents.services.etl.embed_document")
    def test_embed_pending_documents_can_scope_to_one_source(self, mock_embed_document):
        async def _fake_embed(document, markdown_text):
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
        async def _fake_embed(document, markdown_text):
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
