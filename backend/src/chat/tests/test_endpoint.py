"""HTTP contract of the SSE chat endpoint (auth, ownership, streaming)."""

import zlib
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from chat.models import ChatMessage, ChatSession
from chat.services.rag_chain import AnswerResult
from documents.tests.factories import create_document
from users.models import User


class ChatEndpointTests(TransactionTestCase):
    def setUp(self):
        import uuid

        self.user = User.objects.create(
            email="test@example.com", public_id=uuid.uuid4()
        )
        self.user2 = User.objects.create(
            email="other@example.com", public_id=uuid.uuid4()
        )
        self.session = ChatSession.objects.create(user=self.user, name="My session")
        self.client = APIClient()

    def test_ask_requires_auth(self):
        response = self.client.post(
            f"/api/sessions/{self.session.id}/messages/ask/",
            {"content": "hello"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)

    def test_ask_enforces_ownership(self):
        self.client.force_authenticate(user=self.user2)
        response = self.client.post(
            f"/api/sessions/{self.session.id}/messages/ask/",
            {"content": "hello"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)

    def test_ask_sse_streaming(self):
        self.client.force_authenticate(user=self.user)
        with patch("chat.views.RagChatBot.create") as mock_create:
            mock_bot = AsyncMock()

            async def mock_stream(
                content, history, explicit_document_ids=(), fallback_document_ids=()
            ):
                yield {
                    "done": True,
                    "result": AnswerResult(
                        answer="There are 5 documents.",
                        source_urls=[],
                        came_from_structured_facts=True,
                    ),
                    "session_name": None,
                    "documents": [],
                }

            mock_bot.stream_answer = mock_stream
            mock_create.return_value = mock_bot

            response = self.client.post(
                f"/api/sessions/{self.session.id}/messages/ask/",
                {"content": "how many directives"},
                content_type="application/json",
            )
            self.assertIn(response.status_code, (200, 201))

            self.assertTrue(response.streaming)

    def test_a_compressed_answer_still_arrives_word_by_word(self):
        self.client.force_authenticate(user=self.user)
        sent = []

        async def answer(*args, **kwargs):
            for word in ("Banks", " may", " lend"):
                sent.append(word)
                yield {"token": word}
            result = AnswerResult(answer="Banks may lend", source_urls=[])
            yield {"done": True, "result": result, "session_name": None}

        bot = AsyncMock(stream_answer=answer)
        with patch("chat.views.RagChatBot.create", return_value=bot):
            response = self.client.post(
                f"/api/sessions/{self.session.id}/messages/ask/",
                {"content": "May banks lend?"},
                format="json",
                HTTP_ACCEPT_ENCODING="gzip",
            )

            async def received_when_sent():
                gzip = zlib.decompressobj(zlib.MAX_WBITS | 16)
                seen = []
                async for piece in response.streaming_content:
                    if text := gzip.decompress(piece).decode():
                        seen.append((text, len(sent)))
                return seen

            seen = async_to_sync(received_when_sent)()

        self.assertEqual(response["Content-Encoding"], "gzip")
        for count, word in enumerate(("Banks", " may", " lend"), start=1):
            text, sent_so_far = seen[count - 1]
            self.assertIn(word, text)
            self.assertEqual(sent_so_far, count)

    def test_ask_with_document_ids_threads_them_to_the_bot(self):
        """POSTing document_ids must reach stream_answer as
        explicit_document_ids and persist on the human message (issue #46)."""
        self.client.force_authenticate(user=self.user)
        doc = create_document(
            filename="pinned.pdf",
            title="Pinned Doc",
            category="Directives",
            source_url="https://nbe.gov.et/files/pinned-endpoint.pdf",
        )
        captured = {}

        with patch("chat.views.RagChatBot.create") as mock_create:
            mock_bot = AsyncMock()

            async def mock_stream(
                content, history, explicit_document_ids=(), fallback_document_ids=()
            ):
                captured["explicit_document_ids"] = explicit_document_ids
                yield {
                    "done": True,
                    "result": AnswerResult(
                        answer="Summary of the pinned doc.",
                        source_urls=[],
                        came_from_structured_facts=False,
                    ),
                    "session_name": None,
                    "documents": [],
                }

            mock_bot.stream_answer = mock_stream
            mock_create.return_value = mock_bot

            response = self.client.post(
                f"/api/sessions/{self.session.id}/messages/ask/",
                {"content": "Summarize this document", "document_ids": [doc.id]},
                content_type="application/json",
            )
            self.assertIn(response.status_code, (200, 201))

            async def _collect(resp):
                return b"".join([chunk async for chunk in resp.streaming_content])

            body = async_to_sync(_collect)(response).decode()

        self.assertNotIn("RAG chain failed", body)
        self.assertEqual(captured.get("explicit_document_ids"), (doc.id,))
        human = ChatMessage.objects.get(
            session=self.session, role=ChatMessage.Role.HUMAN
        )
        self.assertEqual(human.documents_context, [doc.id])

    def test_ask_rejects_unknown_document_ids(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            f"/api/sessions/{self.session.id}/messages/ask/",
            {"content": "Summarize this document", "document_ids": [999999]},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_human_message_retained_when_stream_fails(self):
        # When the RAG stream raises mid-answer, the user's turn must persist
        # so a retry has context (issue #43, item 6b) — it must NOT be deleted.
        self.client.force_authenticate(user=self.user)
        with patch("chat.views.RagChatBot.create") as mock_create:
            mock_bot = AsyncMock()

            def failing_stream(
                content, history, explicit_document_ids=(), fallback_document_ids=()
            ):
                raise RuntimeError("boom")

            mock_bot.stream_answer = failing_stream
            mock_create.return_value = mock_bot

            response = self.client.post(
                f"/api/sessions/{self.session.id}/messages/ask/",
                {"content": "what does this directive require?"},
                content_type="application/json",
            )

            # Drain the streaming body so the error handler actually runs.
            async def _collect(resp):
                parts = []
                async for chunk in resp.streaming_content:
                    parts.append(chunk)
                return b"".join(parts)

            body = async_to_sync(_collect)(response).decode()

        self.assertIn("come through", body)
        human = ChatMessage.objects.filter(
            session=self.session, role=ChatMessage.Role.HUMAN
        )
        self.assertEqual(
            human.count(),
            1,
            "human message must be retained after a streaming failure",
        )


class ConversationalReferentEndpointTests(TransactionTestCase):
    """The endpoint derives fallback_document_ids from the prior turn's
    pinned documents when the request carries no document_ids (#53)."""

    def setUp(self):
        import uuid

        self.user = User.objects.create(
            email="referent@example.com", public_id=uuid.uuid4()
        )
        self.session = ChatSession.objects.create(user=self.user, name="Referents")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _mock_bot(self, captured: dict):
        from contextlib import contextmanager

        @contextmanager
        def _patched():
            with patch("chat.views.RagChatBot.create") as mock_create:
                mock_bot = AsyncMock()

                async def mock_stream(
                    content,
                    history,
                    explicit_document_ids=(),
                    fallback_document_ids=(),
                ):
                    captured["explicit_document_ids"] = explicit_document_ids
                    captured["fallback_document_ids"] = fallback_document_ids
                    yield {
                        "done": True,
                        "result": AnswerResult(
                            answer="A scoped answer.",
                            source_urls=[],
                            came_from_structured_facts=False,
                        ),
                        "session_name": None,
                        "documents": [],
                    }

                mock_bot.stream_answer = mock_stream
                mock_create.return_value = mock_bot
                yield

        return _patched()

    def _ask(self, content: str):
        response = self.client.post(
            f"/api/sessions/{self.session.id}/messages/ask/",
            {"content": content},
            content_type="application/json",
        )
        self.assertIn(response.status_code, (200, 201))

        async def _collect(resp):
            return b"".join([chunk async for chunk in resp.streaming_content])

        async_to_sync(_collect)(response)

    def test_prior_answer_document_ids_become_the_fallback(self):
        doc = create_document(
            filename="pinned.pdf",
            title="Pinned Doc",
            category="Directives",
            source_url="https://nbe.gov.et/files/pinned-referent.pdf",
        )
        ChatMessage.objects.create(
            session=self.session,
            role=ChatMessage.Role.HUMAN,
            content="Summarize this document",
            documents_context=[doc.id],
        )
        ChatMessage.objects.create(
            session=self.session,
            role=ChatMessage.Role.AI,
            content="The directive says …",
            answer_document_ids=[doc.id],
        )
        captured: dict = {}
        with self._mock_bot(captured):
            self._ask("What does it say about minimum capital?")

        self.assertEqual(captured.get("explicit_document_ids"), ())
        self.assertEqual(captured.get("fallback_document_ids"), (doc.id,))

    def test_no_prior_pinned_documents_yields_empty_fallback(self):
        captured: dict = {}
        with self._mock_bot(captured):
            self._ask("What does this document say about licensing?")

        self.assertEqual(captured.get("fallback_document_ids"), ())

    def test_unscoped_question_still_receives_fallback_ids(self):
        """The fallback is passed unconditionally; the orchestrator decides —
        from the plan's conversation_scope — whether to bind it."""
        doc = create_document(
            filename="pinned.pdf",
            title="Pinned Doc",
            category="Directives",
            source_url="https://nbe.gov.et/files/pinned-referent-2.pdf",
        )
        ChatMessage.objects.create(
            session=self.session,
            role=ChatMessage.Role.AI,
            content="An earlier answer.",
            answer_document_ids=[doc.id],
        )
        captured: dict = {}
        with self._mock_bot(captured):
            self._ask("How many directives did NBE issue last year?")

        self.assertEqual(captured.get("fallback_document_ids"), (doc.id,))
