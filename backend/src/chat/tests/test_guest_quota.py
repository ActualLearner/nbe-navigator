"""Guest message quota: 5 lifetime assistant replies, then 429 (issue #133)."""

import uuid
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIClient

from chat.models import ChatMessage, ChatSession
from chat.services.rag_chain import AnswerResult
from users.models import User


def _guest(user):
    """Mark a user the way SupabaseJWTAuthentication does for anon JWTs."""
    user.auth_is_anonymous = True
    return user


class GuestQuotaTests(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create(
            email="guest@example.com", supabase_id=uuid.uuid4()
        )
        self.session = ChatSession.objects.create(user=self.user)
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _seed_replies(self, count):
        for i in range(count):
            ChatMessage.objects.create(
                session=self.session,
                role=ChatMessage.Role.AI,
                content=f"reply {i}",
            )
        self.user.guest_messages_used += count
        self.user.save(update_fields=["guest_messages_used"])

    def _ask_with_mocked_bot(self, content="hello"):
        with patch("chat.views.RagChatBot.create") as mock_create:
            mock_bot = AsyncMock()

            async def mock_stream(
                content, history, explicit_document_ids=(), fallback_document_ids=()
            ):
                yield {
                    "done": True,
                    "result": AnswerResult(
                        answer="An answer.",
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
                {"content": content},
                content_type="application/json",
            )
            if response.status_code < 300 and response.streaming:

                async def _collect(resp):
                    return b"".join([chunk async for chunk in resp.streaming_content])

                body = async_to_sync(_collect)(response).decode()
                return response.status_code, body
            return response.status_code, None

    def test_guest_under_quota_can_chat(self):
        _guest(self.user)
        self._seed_replies(4)
        status_code, body = self._ask_with_mocked_bot()
        self.assertEqual(status_code, 201)
        self.user.refresh_from_db()
        self.assertEqual(self.user.guest_messages_used, 5)

    def test_guest_at_quota_gets_429_with_code(self):
        _guest(self.user)
        self._seed_replies(5)
        response = self.client.post(
            f"/api/sessions/{self.session.id}/messages/ask/",
            {"content": "hello"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.data["code"], "guest_quota_exhausted")

    def test_sixth_reply_blocked_before_llm(self):
        _guest(self.user)
        self._seed_replies(5)
        with patch("chat.views.RagChatBot.create") as mock_create:
            status_code, _ = self._ask_with_mocked_bot()
            self.assertEqual(status_code, 429)
            mock_create.assert_not_called()
        # Nothing persisted for the blocked turn.
        self.assertFalse(
            ChatMessage.objects.filter(
                session=self.session, role=ChatMessage.Role.HUMAN
            ).exists()
        )

    def test_deleting_replies_does_not_restore_guest_quota(self):
        _guest(self.user)
        self._seed_replies(5)
        ChatMessage.objects.filter(
            session=self.session, role=ChatMessage.Role.AI
        ).delete()

        status_code, _ = self._ask_with_mocked_bot()

        self.assertEqual(status_code, 429)

    def test_deleting_session_does_not_restore_guest_quota(self):
        _guest(self.user)
        self._seed_replies(5)
        self.session.delete()
        self.session = ChatSession.objects.create(user=self.user)

        status_code, _ = self._ask_with_mocked_bot()

        self.assertEqual(status_code, 429)

    def test_signed_in_user_is_not_quoted(self):
        signed_in = User.objects.create(
            email="pro@example.com", supabase_id=uuid.uuid4()
        )
        session = ChatSession.objects.create(user=signed_in)
        for i in range(50):
            ChatMessage.objects.create(
                session=session, role=ChatMessage.Role.AI, content=f"r{i}"
            )
        self.client.force_authenticate(user=signed_in)
        with patch("chat.views.RagChatBot.create"):
            response = self.client.post(
                f"/api/sessions/{session.id}/messages/ask/",
                {"content": "hello"},
                content_type="application/json",
            )
        self.assertIn(response.status_code, (200, 201))

    @override_settings(GUEST_MESSAGE_LIMIT=2)
    def test_limit_respects_setting_override(self):
        _guest(self.user)
        self._seed_replies(2)
        response = self.client.post(
            f"/api/sessions/{self.session.id}/messages/ask/",
            {"content": "hello"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 429)

    @override_settings(GUEST_MESSAGE_LIMIT=1)
    def test_final_allowed_reply_reports_remaining_zero(self):
        _guest(self.user)
        with patch("chat.views.RagChatBot.create"):
            _, body = self._ask_with_mocked_bot()
        self.assertIn('"guest_messages_remaining": 0', body)
