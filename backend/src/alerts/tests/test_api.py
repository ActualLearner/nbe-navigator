import uuid

from django.test import TestCase
from rest_framework.test import APIClient

from alerts.models import AlertSubscription
from documents.tests.factories import source
from users.models import User


def _user(email: str) -> User:
    return User.objects.create(supabase_id=uuid.uuid4(), email=email)


class SubscriptionApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = _user("sub@example.com")
        self.client.force_authenticate(user=self.user)
        self.nbe = source("nbe")
        self.esx = source("esx")

    def test_post_creates_per_source_subscription(self):
        response = self.client.post(
            "/api/alerts/subscriptions/", {"source": "nbe"}, format="json"
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["source"], "nbe")
        self.assertEqual(
            AlertSubscription.objects.filter(user=self.user, source=self.nbe).count(),
            1,
        )

    def test_post_with_null_source_subscribes_to_all_sources(self):
        response = self.client.post(
            "/api/alerts/subscriptions/", {"source": None}, format="json"
        )

        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.data["source"])
        sub = AlertSubscription.objects.get(user=self.user)
        self.assertIsNone(sub.source)

    def test_post_is_idempotent_for_duplicate_subscription(self):
        AlertSubscription.objects.create(user=self.user, source=self.nbe)

        repeat = self.client.post(
            "/api/alerts/subscriptions/", {"source": "nbe"}, format="json"
        )

        self.assertEqual(repeat.status_code, 200)
        self.assertEqual(AlertSubscription.objects.filter(user=self.user).count(), 1)

    def test_post_unknown_source_returns_400(self):
        response = self.client.post(
            "/api/alerts/subscriptions/", {"source": "nope"}, format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(AlertSubscription.objects.count(), 0)

    def test_get_lists_only_own_subscriptions(self):
        AlertSubscription.objects.create(user=self.user, source=self.nbe)
        AlertSubscription.objects.create(user=_user("other@example.com"))

        response = self.client.get("/api/alerts/subscriptions/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["source"], "nbe")

    def test_delete_own_subscription(self):
        sub = AlertSubscription.objects.create(user=self.user, source=self.nbe)

        response = self.client.delete(f"/api/alerts/subscriptions/{sub.id}/")

        self.assertEqual(response.status_code, 204)
        self.assertEqual(AlertSubscription.objects.count(), 0)

    def test_delete_cannot_remove_another_users_subscription(self):
        other_sub = AlertSubscription.objects.create(user=_user("other@example.com"))

        response = self.client.delete(f"/api/alerts/subscriptions/{other_sub.id}/")

        # Fail closed: a foreign id is indistinguishable from no such row.
        self.assertEqual(response.status_code, 404)
        self.assertTrue(AlertSubscription.objects.filter(pk=other_sub.pk).exists())

    def test_requires_authentication(self):
        client = APIClient()

        list_response = client.get("/api/alerts/subscriptions/")
        post_response = client.post("/api/alerts/subscriptions/", {}, format="json")

        self.assertEqual(list_response.status_code, 401)
        self.assertEqual(post_response.status_code, 401)
