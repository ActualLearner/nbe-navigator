from pathlib import Path
from tempfile import NamedTemporaryFile
from unittest.mock import patch

from asgiref.sync import async_to_sync
from django.test import TestCase
from documents.models import Document
from documents.services import etl
from documents.services.pdf_harvester import (
    DiscoveredPdf,
    PdfHarvestSummary,
    PendingPdf,
)


class HarvestAndExtractSeedTests(TestCase):
    @patch("documents.services.etl.time.sleep")
    @patch("documents.services.etl.download_pdf_to_file")
    @patch("documents.services.etl.harvest_pdf_seed")
    def test_harvest_and_extract_seed_persists_markdown(
        self, mock_harvest_pdf_seed, mock_download_pdf_to_file, mock_sleep
    ):
        doc = Document.objects.create(
            filename="seed.pdf",
            title="Seed",
            source_url="https://example.com/seed.pdf",
        )
        discovered_pdf = DiscoveredPdf(
            source_url="https://example.com/seed.pdf",
            title="Seed",
            category="Test",
            source_page="https://example.com/seed",
            upload_year=None,
            upload_month=None,
        )

        temp_file = NamedTemporaryFile(delete=False, suffix=".pdf")
        pdf_path = Path(temp_file.name)
        temp_file.close()

        mock_harvest_pdf_seed.return_value = (
            PdfHarvestSummary(pages_visited=1, pdf_links_found=1, documents_created=0),
            [PendingPdf(document=doc, pdf=discovered_pdf)],
        )
        mock_download_pdf_to_file.return_value = pdf_path

        real_extract = etl.extract_pdf_to_text
        etl.extract_pdf_to_text = lambda path, title=None: "# extracted markdown"

        try:
            summary = etl.harvest_and_extract_seed(
                type("Seed", (), {"url": "https://example.com/seed"})()
            )
            self.assertEqual(summary.pages_visited, 1)

            doc.refresh_from_db()
            self.assertEqual(doc.extracted_markdown, "# extracted markdown")
            self.assertFalse(pdf_path.exists())
            mock_download_pdf_to_file.assert_called_once()
        finally:
            etl.extract_pdf_to_text = real_extract


class EmbedPendingDocumentsTests(TestCase):
    @patch("documents.services.etl.embed_document")
    def test_embed_pending_documents_marks_document_embedded(self, mock_embed_document):
        async def _fake_embed(document, markdown_text):
            return 3

        mock_embed_document.side_effect = _fake_embed

        doc = Document.objects.create(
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
    def test_summarize_embedded_documents_updates_summary(self, mock_generate_summary):
        async def _fake_summary(markdown_text):
            return "Short summary"

        mock_generate_summary.side_effect = _fake_summary

        doc = Document.objects.create(
            filename="summary.pdf",
            title="Summary",
            source_url="https://example.com/summary.pdf",
            embedded=True,
            extracted_markdown="# content\n\n" + "Body text. " * 30,
            summary=None,
        )

        summary_ok, summary_err = etl.summarize_embedded_documents()

        self.assertEqual(summary_ok, 1)
        self.assertEqual(summary_err, 0)

        doc.refresh_from_db()
        self.assertEqual(doc.summary, "Short summary")

    @patch("documents.services.summarizer.generate_summary")
    def test_summarize_embedded_documents_counts_errors(self, mock_generate_summary):
        async def _failing_summary(markdown_text):
            raise RuntimeError("boom")

        mock_generate_summary.side_effect = _failing_summary

        Document.objects.create(
            filename="summary-error.pdf",
            title="Summary Error",
            source_url="https://example.com/summary-error.pdf",
            embedded=True,
            extracted_markdown="# content\n\n" + "Body text. " * 30,
            summary=None,
        )

        summary_ok, summary_err = etl.summarize_embedded_documents()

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
        doc = Document.objects.create(
            filename="tiny.pdf",
            title="Tiny",
            source_url="https://example.com/tiny.pdf",
            embedded=True,
            extracted_markdown="too short",
            summary=None,
        )

        summary_ok, summary_err = etl.summarize_embedded_documents()

        self.assertEqual((summary_ok, summary_err), (0, 0))
        doc.refresh_from_db()
        self.assertEqual(doc.summary, "")
