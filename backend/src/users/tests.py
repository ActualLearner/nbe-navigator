import uuid
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from users.models import User


def create_test_user(
    email: str | None = None, *, anonymous: bool = False, **kwargs
) -> User:
    """Shared test factory for the app that owns :class:`User`.

    Other apps' test suites import this instead of re-implementing user
    creation (DRY). ``anonymous=True`` creates a guest.
    """
    return User.objects.create(
        public_id=uuid.uuid4(),
        email=""
        if anonymous and email is None
        else email or f"{uuid.uuid4()}@example.test",
        is_guest=anonymous,
        **kwargs,
    )


class LastSeenTests(TestCase):
    def test_touch_writes_at_most_hourly(self):
        user = create_test_user("seen@example.com")
        stale = timezone.now() - timedelta(hours=2)
        User.objects.filter(pk=user.pk).update(last_seen_at=stale)
        user.refresh_from_db()
        user.touch()
        user.refresh_from_db()
        self.assertGreater(user.last_seen_at, stale + timedelta(hours=1))
        fresh = user.last_seen_at
        user.touch()
        user.refresh_from_db()
        self.assertEqual(user.last_seen_at, fresh)


class AccountApiTests(TestCase):
    def setUp(self):
        from rest_framework.test import APIClient

        self.user = User.objects.create(
            public_id=uuid.uuid4(), email="account@example.com"
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_account_get_and_patch_profile(self):
        get_response = self.client.get("/api/account/")

        self.assertEqual(get_response.status_code, 200)
        self.assertEqual(get_response.data["email"], "account@example.com")
        self.assertEqual(get_response.data["stats"]["saved_documents"], 0)

        patch_response = self.client.patch(
            "/api/account/",
            {
                "full_name": "NBE Researcher",
                "organization": "Example Fintech",
                "role": "Compliance",
                "preferred_home": "documents",
                "email": "ignored@example.com",
            },
            format="json",
        )

        self.assertEqual(patch_response.status_code, 200)
        self.assertEqual(patch_response.data["full_name"], "NBE Researcher")
        self.assertEqual(patch_response.data["preferred_home"], "documents")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "account@example.com")

    def test_invalid_preferred_home_returns_friendly_payload(self):
        response = self.client.patch(
            "/api/account/", {"preferred_home": "dashboard"}, format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("user_message", response.data)
