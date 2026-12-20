"""HTTP contract of the per-message feedback endpoint (auth, ownership, validation)."""

import uuid

from django.test import TestCase
from rest_framework.test import APIClient

from chat.models import ChatMessage, ChatSession
from users.models import User


class FeedbackEndpointTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(
            email="test@example.com", supabase_id=uuid.uuid4()
        )
        self.other_user = User.objects.create(
            email="other@example.com", supabase_id=uuid.uuid4()
        )
        self.session = ChatSession.objects.create(user=self.user, name="My session")
        self.message = ChatMessage.objects.create(
            session=self.session,
            role=ChatMessage.Role.AI,
            content="An answer.",
        )
        self.url = (
            f"/api/sessions/{self.session.id}/messages/{self.message.id}/feedback/"
        )
        self.client = APIClient()

    def test_requires_auth(self):
        response = self.client.post(
            self.url, {"feedback": "up"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 401)

    def test_other_users_session_is_404(self):
        """Fail closed: another user's message must be indistinguishable from
        a missing one."""
        self.client.force_authenticate(user=self.other_user)
        response = self.client.post(
            self.url, {"feedback": "up"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 404)

    def test_missing_message_is_404(self):
        self.client.force_authenticate(user=self.user)
        url = f"/api/sessions/{self.session.id}/messages/999999/feedback/"
        response = self.client.post(
            url, {"feedback": "up"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 404)

    def test_invalid_value_is_400(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            self.url, {"feedback": "meh"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        self.message.refresh_from_db()
        self.assertIsNone(self.message.feedback)

    def test_set_up(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            self.url, {"feedback": "up"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["feedback"], "up")
        self.message.refresh_from_db()
        self.assertEqual(self.message.feedback, "up")

    def test_set_down(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            self.url, {"feedback": "down"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["feedback"], "down")

    def test_clear_with_null(self):
        """null clears previously stored feedback (None = no feedback)."""
        self.message.feedback = "up"
        self.message.save()
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            self.url, {"feedback": None}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["feedback"])
        self.message.refresh_from_db()
        self.assertIsNone(self.message.feedback)

    def test_missing_field_is_400(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(self.url, {}, content_type="application/json")
        self.assertEqual(response.status_code, 400)

    def test_human_message_accepts_feedback(self):
        # Documented contract decision: feedback is accepted on any owned
        # message regardless of role — simplest ownership-only authorization.
        human_message = ChatMessage.objects.create(
            session=self.session, role=ChatMessage.Role.HUMAN, content="A question."
        )
        url = f"/api/sessions/{self.session.id}/messages/{human_message.id}/feedback/"
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            url, {"feedback": "down"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        human_message.refresh_from_db()
        self.assertEqual(human_message.feedback, "down")
