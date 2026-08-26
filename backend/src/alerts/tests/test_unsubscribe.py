import uuid

from alerts.models import AlertSubscription
from django.test import TestCase
from documents.tests.factories import source
from rest_framework.test import APIClient
from users.models import User


class UnsubscribeTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create(
            supabase_id=uuid.uuid4(), email="bye@example.com"
        )
        self.nbe = source("nbe")

    def test_one_click_unsubscribe_without_login(self):
        sub = AlertSubscription.objects.create(user=self.user, source=self.nbe)

        response = self.client.get(f"/api/alerts/unsubscribe/{sub.unsubscribe_token}/")

        # Logged-out GET on an API path must still land on the confirmation
        # page — no auth header, no DRF 401.
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response["Content-Type"])
        self.assertFalse(AlertSubscription.objects.filter(pk=sub.pk).exists())

    def test_confirmation_page_offers_reenable_path(self):
        sub = AlertSubscription.objects.create(user=self.user)

        response = self.client.get(f"/api/alerts/unsubscribe/{sub.unsubscribe_token}/")

        self.assertContains(response, "/account")
        self.assertIn("unsubscribed", response.content.decode().lower())

    def test_unknown_or_used_token_is_invalid_page(self):
        response = self.client.get("/api/alerts/unsubscribe/not-a-real-token/")

        self.assertEqual(response.status_code, 404)
        self.assertIn("text/html", response["Content-Type"])
        # Single-purpose: a spent token never works twice.
        sub = AlertSubscription.objects.create(user=self.user)
        token = sub.unsubscribe_token
        self.client.get(f"/api/alerts/unsubscribe/{token}/")
        repeat = self.client.get(f"/api/alerts/unsubscribe/{token}/")
        self.assertEqual(repeat.status_code, 404)
