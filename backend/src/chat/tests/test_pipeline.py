"""The single answer pipeline, driven through injected fakes.

Asserts on the typed ``AnswerResult`` (answer text, cited source URLs,
came-from-structured-facts flag) — no environment mutation, no patching of
internals.
"""

from chat.services.rag_chain import RagChatBot
from django.test import TransactionTestCase
from documents.tests.factories import create_document
from langchain_core.documents import Document as LCDocument
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from .helpers import drain as _drain
from .test_orchestrator import FakeVectorAdapter


class AnswerPipelineTests(TransactionTestCase):
    def _bot(self, reply: str, docs: list) -> RagChatBot:
        llm = GenericFakeChatModel(messages=iter([AIMessage(content=reply)]))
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
            "Capital requirements apply.<n>Capital Requirements Chat</n>", docs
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
        self.assertEqual(result.answer, "Capital requirements apply.")
        self.assertEqual(done["session_name"], "Capital Requirements Chat")
        # Citations de-duplicated in retrieval order.
        self.assertEqual(
            result.source_urls,
            ["https://nbe.gov.et/files/a.pdf", "https://nbe.gov.et/files/b.pdf"],
        )
        # Tokens streamed before the terminal event.
        self.assertTrue(tokens)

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
            result.answer.splitlines()[0],
            "- Total matching documents matching category Directives / 2024: 1",
        )
        self.assertIn("Directive C", result.answer)
        self.assertEqual(result.source_urls, [doc.source_url])
        self.assertEqual([d["id"] for d in done["documents"]], [doc.id])
