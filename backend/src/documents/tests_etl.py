from unittest.mock import patch

from asgiref.sync import async_to_sync
from django.test import TestCase

from documents.models import Document
from documents.services import etl


class ClaimPendingEmbeddableDocumentTests(TestCase):
    def test_claims_only_documents_with_markdown(self):
        no_markdown = Document.objects.create(
            filename="no_markdown.pdf",
            title="No Markdown",
            source_url="https://example.com/no-markdown.pdf",
            embedded=False,
            extracted_markdown="",
        )
        embeddable = Document.objects.create(
            filename="embeddable.pdf",
            title="Embeddable",
            source_url="https://example.com/embeddable.pdf",
            embedded=False,
            extracted_markdown="# content",
        )

        claimed = etl.claim_pending_embeddable_document("worker-1")
        self.assertIsNotNone(claimed)
        self.assertEqual(claimed.pk, embeddable.pk)

        no_markdown.refresh_from_db()
        self.assertIsNone(no_markdown.processing_by)

    def test_claim_is_exclusive(self):
        doc = Document.objects.create(
            filename="exclusive.pdf",
            title="Exclusive",
            source_url="https://example.com/exclusive.pdf",
            embedded=False,
            extracted_markdown="# content",
        )

        first = etl.claim_pending_embeddable_document("worker-1")
        second = etl.claim_pending_embeddable_document("worker-2")

        self.assertIsNotNone(first)
        self.assertEqual(first.pk, doc.pk)
        self.assertIsNone(second)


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
        self.assertIsNone(doc.processing_by)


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
            extracted_markdown="# content",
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
            extracted_markdown="# content",
            summary=None,
        )

        summary_ok, summary_err = etl.summarize_embedded_documents()

        self.assertEqual(summary_ok, 0)
        self.assertEqual(summary_err, 1)


class SummarizerThresholdTests(TestCase):
    def test_short_markdown_returns_fallback_without_llm_call(self):
        from documents.services.summarizer import FALLBACK_MESSAGE, generate_summary

        short_markdown = "This is a very short document."
        summary = async_to_sync(generate_summary)(short_markdown)
        self.assertEqual(summary, FALLBACK_MESSAGE)

