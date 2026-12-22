"""The single answer pipeline, driven through injected fakes.

Asserts on the typed ``AnswerResult`` (answer text, cited source URLs,
came-from-structured-facts flag) — no environment mutation, no patching of
internals.
"""

from datetime import UTC, datetime
from unittest.mock import patch

from django.test import TransactionTestCase

from chat.services.rag_chain import RagChatBot
from chat.services.small_talk import small_talk_reply
from core.document import Chunk as LCDocument
from core.llm import FakeLLMClient
from core.prompts import AIMessage, HumanMessage
from documents.tests import factories
from documents.tests.factories import create_document

from .helpers import drain as _drain
from .test_orchestrator import FakeVectorAdapter


class AnswerPipelineTests(TransactionTestCase):
    def setUp(self):
        factories.seed_sources()

    def _bot(self, reply: str, docs: list) -> RagChatBot:
        llm = FakeLLMClient(responses=[reply])
        return RagChatBot(FakeVectorAdapter(docs), llm)

    @staticmethod
    def _chunk(url: str, text: str) -> LCDocument:
        return LCDocument(page_content=text, metadata={"source_url": url})

    def test_llm_path_returns_typed_result_with_citations(self):
        docs = [
            self._chunk("https://nbe.gov.et/files/a.pdf", "capital rules"),
            self._chunk("https://nbe.gov.et/files/b.pdf", "lending limits"),
            self._chunk("https://nbe.gov.et/files/b.pdf", "more lending"),
        ]
        bot = self._bot(
            "Capital requirements apply [1].<n>Capital Requirements Chat</n>", docs
        )

        events = list(
            _drain(
                bot.stream_answer(
                    "What are the minimum capital requirements?", history=[]
                )
            )
        )

        tokens = [e for e in events if "token" in e]
        done = events[-1]
        self.assertTrue(done["done"])

        result = done["result"]
        self.assertFalse(result.came_from_structured_facts)
        # Title split out of the streamed answer.
        self.assertEqual(result.answer, "Capital requirements apply [1].")
        self.assertEqual(done["session_name"], "Capital Requirements Chat")
        # What was searched but not cited (b.pdf) is not a source.
        self.assertEqual(result.source_urls, ["https://nbe.gov.et/files/a.pdf"])
        # Tokens streamed before the terminal event.
        self.assertTrue(tokens)

    def test_the_model_is_told_todays_date(self):
        with patch("django.utils.timezone.now") as now:
            now.return_value = datetime(2026, 12, 2, 9, tzinfo=UTC)
            prompt = self._bot("", [])._qa_prompt(is_new_session=False)
        system = prompt.format_messages(
            input="?", chat_history=[], structured_facts="", context=""
        )[0]
        self.assertIn("today is 2 December 2026.", system["content"])

    def test_a_greeting_searches_nothing_and_does_not_name_the_chat(self):
        adapter = FakeVectorAdapter([self._chunk("https://nbe.gov.et/a.pdf", "text")])
        llm = FakeLLMClient(["Capital is 10% [1].<n>Capital rules</n>"])
        bot = RagChatBot(adapter, llm)

        for greeting in ("hi", "Hello Birr AI!", "ሰላም", "Thank you so much."):
            with self.subTest(greeting=greeting):
                (event,) = _drain(bot.stream_answer(greeting, history=[]))
                self.assertTrue(event["small_talk"])
                self.assertEqual(event["result"].source_urls, [])
                self.assertIsNone(event["session_name"])
        self.assertEqual((adapter.calls, llm._call_count), ([], 0))

        history = [HumanMessage("hi"), AIMessage("Hello!")]
        done = list(_drain(bot.stream_answer("What is the capital rule?", history)))[-1]
        self.assertEqual(done["session_name"], "Capital rules")

    def test_a_question_that_starts_with_a_greeting_is_still_a_question(self):
        for question in ("Hi, what is the reserve requirement?", "help me open a bank"):
            with self.subTest(question=question):
                self.assertIsNone(small_talk_reply(question))

    def test_structured_path_answers_from_database_facts_without_llm(self):
        doc = create_document(
            filename="c.pdf",
            title="Directive C",
            category="Directives",
            source_url="https://nbe.gov.et/files/c.pdf",
            upload_year=2024,
            upload_month=6,
        )
        bot = self._bot("this reply must never be used", [])

        events = list(
            _drain(bot.stream_answer("How many directives from 2024?", history=[]))
        )

        done = events[-1]
        self.assertTrue(done["done"])
        result = done["result"]
        self.assertTrue(result.came_from_structured_facts)
        self.assertEqual(
            result.answer,
            "The collection has 1 document in Directives or Domestic Directives (2024):",
        )
        self.assertEqual(done["session_name"], "How many directives from 2024?")
        self.assertEqual(result.source_urls, [doc.source_url])
        self.assertEqual([d["id"] for d in done["documents"]], [doc.id])
