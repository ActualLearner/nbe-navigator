from unittest.mock import AsyncMock, MagicMock, patch

from django.test import TransactionTestCase

from chat.services.rag_chain import RagChatBot
from core.document import Chunk as LCDocument
from core.llm import GeminiClient, GroqClient
from core.prompts import AIMessage, HumanMessage
from documents.tests import factories

from .helpers import drain as _drain
from .test_orchestrator import FakeVectorAdapter


class RagPipelineExtendedTests(TransactionTestCase):
    def setUp(self):
        factories.seed_sources()

    @staticmethod
    def _chunk(url: str, text: str) -> LCDocument:
        return LCDocument(page_content=text, metadata={"source_url": url})

    def test_token_streaming_with_mocked_groq(self):
        chunks = [
            self._chunk(
                "https://nbe.gov.et/a.pdf", "Capital requirement is 5 billion birr."
            ),
        ]
        vector_store = FakeVectorAdapter(chunks)

        with patch("groq.AsyncGroq"), patch("groq.Groq"):
            groq_llm = GroqClient(model="llama-3.3-70b-versatile")

        # Mock astream to yield specific tokens
        async def mock_astream(messages):
            for token in [
                "Minimum ",
                "capital ",
                "is ",
                "5 billion birr.",
                "\n<n>Capital Directive</n>",
            ]:
                yield token

        groq_llm.astream = mock_astream

        bot = RagChatBot(vector_store, groq_llm)
        events = list(
            _drain(bot.stream_answer("What is the capital requirement?", history=[]))
        )

        tokens = [e["token"] for e in events if "token" in e]
        self.assertEqual(
            tokens,
            [
                "Minimum ",
                "capital ",
                "is ",
                "5 billion birr.",
                "\n<n>Capital Directive</n>",
            ],
        )

        done = events[-1]
        self.assertTrue(done["done"])
        self.assertEqual(done["session_name"], "Capital Directive")
        self.assertEqual(done["result"].answer, "Minimum capital is 5 billion birr.")

    def test_empty_history_vs_multi_turn_history(self):
        chunks = [
            self._chunk("https://nbe.gov.et/rules.pdf", "Rules content"),
        ]
        vector_store = FakeVectorAdapter(chunks)

        with patch("groq.AsyncGroq"), patch("groq.Groq"):
            mock_llm = GroqClient()

        rephrase_mock = AsyncMock(
            return_value=AIMessage(content="rephrased standalone query")
        )
        mock_llm.ainvoke = rephrase_mock

        async def mock_astream(messages):
            yield "Answer text.<n>Session Title</n>"

        mock_llm.astream = mock_astream

        bot = RagChatBot(vector_store, mock_llm)

        # 1. Empty history: rephrase_mock must NOT be called
        events_empty = list(
            _drain(bot.stream_answer("What are the rules?", history=[]))
        )
        self.assertTrue(events_empty[-1]["done"])
        rephrase_mock.assert_not_called()

        # 2. Multi-turn history: rephrase_mock MUST be called to rewrite question
        history = [
            HumanMessage("Tell me about NBE directives"),
            AIMessage("NBE issues directives for banks."),
        ]
        events_multi = list(
            _drain(bot.stream_answer("What are their capital rules?", history=history))
        )
        self.assertTrue(events_multi[-1]["done"])
        self.assertEqual(rephrase_mock.call_count, 1)

    def test_source_extraction_and_deduplication(self):
        chunks = [
            self._chunk("https://nbe.gov.et/doc1.pdf", "Excerpt 1"),
            self._chunk("https://nbe.gov.et/doc2.pdf", "Excerpt 2"),
            self._chunk("https://nbe.gov.et/doc1.pdf", "Excerpt 3 (duplicate URL)"),
            LCDocument(page_content="No metadata chunk", metadata={}),
        ]
        vector_store = FakeVectorAdapter(chunks)

        with patch("groq.AsyncGroq"), patch("groq.Groq"):
            mock_llm = GroqClient()

        async def mock_astream(messages):
            yield "One rule [2]. Another [1]. Again [2].<n>Test Citation Title</n>"

        mock_llm.astream = mock_astream

        bot = RagChatBot(vector_store, mock_llm)
        events = list(
            _drain(bot.stream_answer("Where do I find capital rules?", history=[]))
        )

        done = events[-1]
        result = done["result"]
        # Each cited document once, in the order the answer cites them.
        self.assertEqual(
            result.source_urls,
            ["https://nbe.gov.et/doc2.pdf", "https://nbe.gov.et/doc1.pdf"],
        )

    def test_gemini_client_streaming_and_roles(self):
        with patch("google.genai.Client") as mock_client_cls:
            mock_client = MagicMock()
            mock_client_cls.return_value = mock_client

            gemini_llm = GeminiClient(model="gemini-2.5-flash")

            # Mock astream on gemini_llm directly
            async def mock_gemini_astream(messages):
                yield "Gemini token 1 "
                yield "Gemini token 2 [1]<n>Gemini Chat</n>"

            gemini_llm.astream = mock_gemini_astream

            vector_store = FakeVectorAdapter(
                [self._chunk("https://nbe.gov.et/gem.pdf", "Gemini text")]
            )
            bot = RagChatBot(vector_store, gemini_llm)

            events = list(_drain(bot.stream_answer("Question for Gemini", history=[])))
            tokens = [e["token"] for e in events if "token" in e]
            self.assertEqual(
                tokens, ["Gemini token 1 ", "Gemini token 2 [1]<n>Gemini Chat</n>"]
            )
            done = events[-1]
            self.assertEqual(done["session_name"], "Gemini Chat")
            self.assertEqual(done["result"].answer, "Gemini token 1 Gemini token 2 [1]")
            self.assertEqual(done["result"].source_urls, ["https://nbe.gov.et/gem.pdf"])
