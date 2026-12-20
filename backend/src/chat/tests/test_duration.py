"""Answer latency capture: duration_ms persisted on the assistant message."""

import uuid

from asgiref.sync import async_to_sync
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from chat.models import ChatMessage, ChatSession
from chat.services.rag_chain import AnswerResult
from users.models import User


class DurationCaptureTests(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create(
            email="test@example.com", supabase_id=uuid.uuid4()
        )
        self.session = ChatSession.objects.create(user=self.user, name="Timed session")
        self.client = APIClient()

    def _ask(self, stream_answer):
        from unittest.mock import patch

        self.client.force_authenticate(user=self.user)

        with patch("chat.views.RagChatBot.create") as mock_create:
            mock_bot = type(mock_create.return_value)()
            mock_bot.stream_answer = stream_answer
            mock_create.return_value = mock_bot

            response = self.client.post(
                f"/api/sessions/{self.session.id}/messages/ask/",
                {"content": "how many directives"},
                content_type="application/json",
            )
            self.assertIn(response.status_code, (200, 201))

            # Drain the streaming body so the done event (which persists the
            # AI message) actually executes.
            async def _collect(resp):
                return b"".join([chunk async for chunk in resp.streaming_content])

            async_to_sync(_collect)(response)

    def test_duration_ms_saved_on_assistant_message(self):
        async def stream(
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

        self._ask(stream)

        ai_message = ChatMessage.objects.get(
            session=self.session, role=ChatMessage.Role.AI
        )
        self.assertIsNotNone(ai_message.duration_ms)
        self.assertGreater(ai_message.duration_ms, 0)

    def test_human_message_has_no_duration(self):
        """duration_ms measures answer generation only; the human turn has none."""

        async def stream(
            content, history, explicit_document_ids=(), fallback_document_ids=()
        ):
            yield {
                "done": True,
                "result": AnswerResult(
                    answer="ok", source_urls=[], came_from_structured_facts=False
                ),
                "session_name": None,
                "documents": [],
            }

        self._ask(stream)

        human_message = ChatMessage.objects.get(
            session=self.session, role=ChatMessage.Role.HUMAN
        )
        self.assertIsNone(human_message.duration_ms)
