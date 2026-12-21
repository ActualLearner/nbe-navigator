"""Sentry performance tracing around the RAG answer pipeline.

Runs the real SDK with the production options and records what it would
send, so a transaction that never collects its stage spans fails here.
"""

from django.test import TransactionTestCase

from chat.services.rag_chain import RagChatBot
from config.test_sentry import recording_sentry
from core.document import Chunk as LCDocument
from core.llm import FakeLLMClient

from .helpers import drain as _drain
from .test_orchestrator import FakeVectorAdapter

QUESTION = "What are the minimum capital requirements for payment issuers?"
DOCS = [
    LCDocument(
        page_content="capital requirements text",
        metadata={"source_url": "https://nbe.gov.et/files/a.pdf"},
    ),
    LCDocument(
        page_content="licensing terms text",
        metadata={"source_url": "https://nbe.gov.et/files/b.pdf"},
    ),
]


class PipelineTracingTests(TransactionTestCase):
    def _bot(self) -> RagChatBot:
        llm = FakeLLMClient(responses=["Capital is …"])
        return RagChatBot(FakeVectorAdapter(DOCS), llm)

    def test_one_chat_answer_transaction_holds_each_stage(self):
        baseline = list(_drain(self._bot().stream_answer(QUESTION, history=[])))

        with recording_sentry(trace_everything=True) as sent:
            instrumented = list(_drain(self._bot().stream_answer(QUESTION, history=[])))

        answers = [t for t in sent if t.get("transaction") == "chat.answer"]
        self.assertEqual(len(answers), 1)
        stages = {span["op"] for span in answers[0].get("spans", [])}
        self.assertIn("retrieval.semantic", stages)
        self.assertIn("llm.generation", stages)
        # Instrumentation is pure passthrough: the same events, in order.
        self.assertEqual(baseline, instrumented)
