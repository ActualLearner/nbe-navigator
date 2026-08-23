"""Sentry performance tracing around the RAG answer pipeline.

The SDK already no-ops safely without SENTRY_DSN (settings.py D43 block);
these tests mock its entry points to prove the instrumentation wraps the
right stages *without altering* what stream_answer yields.
"""

from unittest.mock import MagicMock, patch

from chat.services.rag_chain import RagChatBot
from django.test import TransactionTestCase
from langchain_core.documents import Document as LCDocument
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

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
        llm = GenericFakeChatModel(messages=iter([AIMessage(content="Capital is …")]))
        return RagChatBot(FakeVectorAdapter(DOCS), llm)

    def test_tracing_wraps_pipeline_without_changing_output(self):
        # Baseline: identical inputs, no instrumentation mocks.
        baseline = list(_drain(self._bot().stream_answer(QUESTION, history=[])))

        with patch("chat.services.rag_chain.sentry_sdk") as mock_sdk:
            mock_sdk.start_transaction.return_value = MagicMock()
            mock_sdk.start_span.return_value = MagicMock()

            instrumented = list(_drain(self._bot().stream_answer(QUESTION, history=[])))

            # The transaction opens once for the whole pipeline and closes.
            mock_sdk.start_transaction.assert_called_once()
            _, kwargs = mock_sdk.start_transaction.call_args
            self.assertEqual(kwargs.get("name"), "chat.answer")
            mock_sdk.start_transaction.return_value.finish.assert_called_once()

            # Stage spans are opened around retrieval and generation.
            span_names = {
                call.kwargs.get("name") for call in mock_sdk.start_span.call_args_list
            }
            self.assertIn("retrieval.semantic", span_names)
            self.assertIn("llm.generation", span_names)

        # Instrumentation must be pure passthrough: byte-identical event flow.
        self.assertEqual(baseline, instrumented)
