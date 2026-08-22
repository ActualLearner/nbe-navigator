from unittest.mock import patch

from django.test import SimpleTestCase, TestCase
from documents.services import etl
from documents.services.summarizer import (
    ELISION_MARKER,
    MAX_INPUT_TOKENS,
    fit_to_token_budget,
)
from documents.services.token_utils import estimate_tokens
from documents.tests.factories import create_document


class FitToTokenBudgetTests(SimpleTestCase):
    def test_small_text_passes_through_unchanged(self):
        text = "# Doc\n\nShort body."
        self.assertEqual(fit_to_token_budget(text), text)

    def test_oversized_text_keeps_head_and_tail_within_budget(self):
        text = "HEAD-MARKER " + ("filler words here " * 30000) + " TAIL-MARKER"
        trimmed = fit_to_token_budget(text)
        self.assertIn("HEAD-MARKER", trimmed)
        self.assertIn("TAIL-MARKER", trimmed)
        self.assertIn(ELISION_MARKER.strip(), trimmed)
        # Small tolerance for the elision marker itself.
        self.assertLessEqual(estimate_tokens(trimmed), MAX_INPUT_TOKENS + 50)


class SummarizeQueueTests(TestCase):
    @patch("documents.services.summarizer.generate_summary")
    def test_unembedded_documents_are_summarized(self, mock_generate_summary):
        # Summaries must not wait for the quota-limited embed stage.
        async def _fake_summary(markdown_text):
            return "Queue summary"

        mock_generate_summary.side_effect = _fake_summary

        doc = create_document(
            filename="unembedded.pdf",
            title="Unembedded",
            source_url="https://example.com/unembedded.pdf",
            embedded=False,
            extracted_markdown="# content\n\n" + "Body text. " * 30,
            summary=None,
        )

        summary_ok, summary_err = etl.summarize_pending_documents()

        self.assertEqual((summary_ok, summary_err), (1, 0))
        doc.refresh_from_db()
        self.assertEqual(doc.summary, "Queue summary")

    @patch("documents.services.summarizer.generate_summary")
    def test_documents_without_markdown_are_not_queued(self, mock_generate_summary):
        create_document(
            filename="empty.pdf",
            title="Empty",
            source_url="https://example.com/empty.pdf",
            extracted_markdown="",
            summary=None,
        )
        create_document(
            filename="never-extracted.pdf",
            title="Never",
            source_url="https://example.com/never.pdf",
            extracted_markdown=None,
            summary=None,
        )

        summary_ok, summary_err = etl.summarize_pending_documents()

        self.assertEqual((summary_ok, summary_err), (0, 0))
        mock_generate_summary.assert_not_called()


class LeakedPrefixTests(SimpleTestCase):
    """The system prompt's own wording sometimes gets echoed back as a prefix
    ("Here is a 2-sentence summary of the document: ...") — it must be stripped
    deterministically before the summary is stored."""

    def test_strips_leaked_prefix(self):
        from documents.services.summarizer import _strip_leaked_prefix

        self.assertEqual(
            _strip_leaked_prefix(
                "Here is a 2-sentence summary of the document: "
                "The NBE sets reserve requirements."
            ),
            "The NBE sets reserve requirements.",
        )

    def test_strips_range_variant(self):
        from documents.services.summarizer import _strip_leaked_prefix

        self.assertEqual(
            _strip_leaked_prefix(
                "Here is a 1-2 sentence summary of the document:"
                "\n\nBanks must hold 10%."
            ),
            "Banks must hold 10%.",
        )

    def test_normal_summary_untouched(self):
        from documents.services.summarizer import _strip_leaked_prefix

        self.assertEqual(
            _strip_leaked_prefix("This document outlines capital requirements."),
            "This document outlines capital requirements.",
        )
