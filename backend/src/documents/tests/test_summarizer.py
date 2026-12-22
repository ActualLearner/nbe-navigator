import asyncio
from unittest.mock import AsyncMock, patch

from django.test import SimpleTestCase, TestCase, override_settings

from core.llm import LLMUnavailableError
from documents.models import Document
from documents.services import etl
from documents.services.summarizer import (
    ELISION_MARKER,
    MAX_INPUT_TOKENS,
    _get_summarizer_client,
    fit_to_token_budget,
)
from documents.services.token_utils import estimate_prompt_tokens, estimate_tokens
from documents.tests.factories import create_document

LONG_MARKDOWN = "# Report\n\n" + "Banks must hold the minimum capital. " * 30
SCATTERED = "# Penalty directive\n\n" + "\n\n".join(
    f"## Page {n}\n\nwww.example.com\n\n!\"#$%&' ()*+ {n}/2005 ..... ____"
    for n in range(1, 60)
)

# Counted offline with tiktoken's o200k_base, the tokenizer family of gpt-oss.
AMHARIC = (
    "የኢትዮጵያ ብሔራዊ ባንክ ለሁሉም ባንኮች ዝቅተኛ የተከፈለ ካፒታል መስፈርት አውጥቷል። "
    "ባንኮች ይህንን መመሪያ በአንድ ዓመት ውስጥ ማሟላት አለባቸው።"
)
AMHARIC_REAL_TOKENS = 171


class PromptTokenEstimateTests(SimpleTestCase):
    def test_ethiopic_text_is_not_undercounted(self):
        self.assertGreaterEqual(estimate_prompt_tokens(AMHARIC), AMHARIC_REAL_TOKENS)

    def test_english_counts_as_before(self):
        text = "Banks must hold the minimum paid-up capital. " * 50
        self.assertEqual(estimate_prompt_tokens(text), estimate_tokens(text))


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

    def test_an_amharic_document_is_cut_to_what_the_model_accepts(self):
        # Like the 59 documents Groq refused every hour (Dec 2026): ~38k chars.
        text = "# ገቢ ለልማት\n\n" + (AMHARIC + "\n\n") * 400
        trimmed = fit_to_token_budget(text)
        self.assertTrue(trimmed.startswith("# ገቢ ለልማት"))
        self.assertIn(ELISION_MARKER.strip(), trimmed)
        self.assertLessEqual(estimate_prompt_tokens(trimmed), MAX_INPUT_TOKENS)
        # At over two tokens a character, 4,000 tokens is under 2,000
        # characters. The old cut kept 16,000 (~29,000 tokens).
        self.assertLess(len(trimmed), MAX_INPUT_TOKENS // 2)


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


class NothingToSummarizeTests(TestCase):
    """A document that says too little gets no summary, and none made up from its title."""

    def _summarize(self, markdown: str, answer: str) -> tuple[list, Document]:
        asked = []

        class Model:
            async def ainvoke(self, messages):
                asked.append(messages[-1]["content"])
                return type("R", (), {"content": answer})()

        document = create_document(extracted_markdown=markdown, summary=None)
        with patch("documents.services.summarizer.ChatGroq", Model):
            result = etl.summarize_pending_documents()
        self.assertEqual(result, (int(answer != "NONE" and bool(asked)), 0))
        document.refresh_from_db()
        return asked, document

    def test_a_watermark_and_symbols_are_not_sent_to_a_model(self):
        self.assertGreater(len(SCATTERED), 2000)
        asked, document = self._summarize(SCATTERED, "It sets penalties.")
        self.assertEqual((asked, document.summary), ([], ""))

    def test_the_model_can_say_that_the_text_says_nothing(self):
        asked, document = self._summarize(LONG_MARKDOWN, "NONE")
        self.assertEqual((len(asked), document.summary), (1, ""))

    def test_the_model_reads_the_title_and_the_readable_lines(self):
        asked, document = self._summarize(
            f"{SCATTERED}\n\n{LONG_MARKDOWN}", "Banks hold capital."
        )
        self.assertEqual(document.summary, "Banks hold capital.")
        self.assertIn("# Penalty directive", asked[0])
        self.assertEqual(asked[0].count("www.example.com"), 1)
        self.assertNotIn("____", asked[0])

    @override_settings(LLM_CHAIN="groq:a,gemini:b,gemini:c,groq:d")
    def test_summaries_leave_the_chats_first_model_alone(self):
        with patch("documents.services.summarizer.build_llm") as build:
            _get_summarizer_client()
        self.assertEqual(
            build.call_args.args[0], ["gemini:b", "gemini:c", "groq:a", "groq:d"]
        )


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


class PayloadShrinkTests(SimpleTestCase):
    """Groq's free tier rejects requests over its token ceiling with a 413.
    The chars/4 estimate can undershoot real tokenization on number-heavy
    text, so the summarizer must shrink the input and retry instead of
    burning all attempts."""

    def _run(self, invoke_fn):
        import asyncio

        from documents.services import summarizer

        long_markdown = "# Report\n\n" + "\n\n".join(
            f"Reserves of bank {n}: 12345 67890." for n in range(3000)
        )

        class MockChain:
            def __init__(self, fn):
                self.fn = fn

            def invoke(self, messages):
                class PromptVal:
                    def to_string(self):
                        return str(messages)

                return self.fn(PromptVal())

        with patch.object(summarizer, "ChatGroq", lambda **_kw: MockChain(invoke_fn)):
            return asyncio.run(summarizer.generate_summary(long_markdown))

    def test_shrinks_input_on_413_and_succeeds(self):
        calls = []

        def invoke_fn(prompt_value):
            calls.append(len(prompt_value.to_string()))
            if len(calls) == 1:
                err = Exception("Error code: 413 - Payload Too Large")
                err.status_code = 413
                raise err
            return type("R", (), {"content": "Short summary."})()

        summary = self._run(invoke_fn)
        self.assertEqual(summary, "Short summary.")
        self.assertEqual(len(calls), 2)
        self.assertLess(calls[1], calls[0])

    def test_gives_up_after_floor(self):
        def always_413(prompt_value):
            err = Exception("Error code: 413 - Payload Too Large")
            err.status_code = 413
            raise err

        summary = self._run(always_413)
        self.assertIsNone(summary)


class SummaryClientLifecycleTests(SimpleTestCase):
    """Each summary call runs in its own asyncio.run() in the ETL."""

    def test_generate_summary_closes_its_client_in_the_loop_that_opened_it(self):
        from documents.services import summarizer

        opened: list[tuple[object, asyncio.AbstractEventLoop]] = []
        closed: list[tuple[object, asyncio.AbstractEventLoop]] = []

        class LoopBoundClient:
            def __init__(self):
                opened.append((self, asyncio.get_running_loop()))

            async def ainvoke(self, messages):
                return type("R", (), {"content": "Short summary."})()

            async def aclose(self):
                closed.append((self, asyncio.get_running_loop()))

        with patch.object(summarizer, "ChatGroq", LoopBoundClient):
            for _ in range(2):
                self.assertEqual(
                    asyncio.run(summarizer.generate_summary(LONG_MARKDOWN)),
                    "Short summary.",
                )

        self.assertEqual(len(opened), 2)
        self.assertEqual(closed, opened)
        self.assertIsNot(opened[0][1], opened[1][1])

    def test_generate_summary_closes_the_client_when_provider_is_unavailable(self):
        from documents.services import summarizer

        closed = []

        class UnavailableClient:
            async def ainvoke(self, messages):
                raise LLMUnavailableError("every provider is cooling down")

            async def aclose(self):
                closed.append(asyncio.get_running_loop())

        with patch.object(summarizer, "ChatGroq", UnavailableClient):
            with self.assertRaises(LLMUnavailableError):
                asyncio.run(summarizer.generate_summary(LONG_MARKDOWN))

        self.assertEqual(len(closed), 1)

    def test_generate_summary_closes_a_client_without_aclose(self):
        from documents.services import summarizer

        class PlainClient:
            async def ainvoke(self, messages):
                return type("R", (), {"content": "Plain summary."})()

        with patch.object(summarizer, "ChatGroq", PlainClient):
            summary = asyncio.run(summarizer.generate_summary(LONG_MARKDOWN))
        self.assertEqual(summary, "Plain summary.")

    def test_generate_summary_closes_the_client_when_it_returns_none(self):
        from documents.services import summarizer

        closed = []

        class EmptyClient:
            async def ainvoke(self, messages):
                return type("R", (), {"content": ""})()

            async def aclose(self):
                closed.append(asyncio.get_running_loop())

        async def run():
            return await summarizer.generate_summary(LONG_MARKDOWN)

        with (
            patch.object(summarizer, "ChatGroq", EmptyClient),
            patch.object(summarizer.asyncio, "sleep", AsyncMock()),
        ):
            self.assertIsNone(asyncio.run(run()))
        self.assertEqual(len(closed), 1)
