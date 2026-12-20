"""Smoke tests for the read-only admin "Usage overview" view."""

import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from chat.models import ChatMessage, ChatSession

# The admin site authenticates against Django's own user model, not the
# app-level users.User profile table.
User = get_user_model()

# Rendering admin templates resolves hashed static files; tests don't run
# collectstatic, so swap the manifest storage for the plain one.
NO_MANIFEST_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


@override_settings(STORAGES=NO_MANIFEST_STORAGES)
class UsageOverviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_superuser(
            username="admin", email="admin@example.com", password="pw12345!"
        )
        cls.non_staff = User.objects.create_user(username="plain", password="pw12345!")

        profile_user = ChatSession.user.field.related_model.objects.create(
            email="chatter@example.com", supabase_id=uuid.uuid4()
        )
        session = ChatSession.objects.create(user=profile_user, name="S")
        ChatMessage.objects.create(
            session=session, role=ChatMessage.Role.HUMAN, content="q"
        )
        ChatMessage.objects.create(
            session=session,
            role=ChatMessage.Role.AI,
            content="a",
            source_urls=["https://nbe.gov.et/a.pdf"],
            duration_ms=1500,
        )

    def test_staff_gets_200_with_numbers(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("admin:usage-overview"))
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertIn("Usage overview", body)
        # Seeded data shows up: 1 session, 2 messages, one cited answer.
        self.assertIn("1 session", body)
        self.assertIn("2 messages", body)
        self.assertIn("1.5s", body)

    def test_non_staff_is_rejected(self):
        self.client.force_login(self.non_staff)
        response = self.client.get(reverse("admin:usage-overview"))
        self.assertIn(response.status_code, (302, 403))

    def test_anonymous_is_redirected_to_login(self):
        response = self.client.get(reverse("admin:usage-overview"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login", response["Location"])
