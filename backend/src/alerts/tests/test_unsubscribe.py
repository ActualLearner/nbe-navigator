import uuid

from django.test import TestCase, override_settings
from django.urls import resolve
from rest_framework.test import APIClient

from alerts.models import AlertSubscription
from alerts.services.mailer import unsubscribe_url
from documents.tests.factories import source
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

    @override_settings(
        SITE_URL="https://frontend.example", BACKEND_URL="https://api.example"
    )
    def test_email_link_targets_reachable_backend_route(self):
        from urllib.parse import urlsplit

        sub = AlertSubscription.objects.create(user=self.user, source=self.nbe)
        url = urlsplit(unsubscribe_url(sub))

        self.assertEqual(url.netloc, "api.example")
        self.assertEqual(resolve(url.path).url_name, "alert-unsubscribe")
        self.assertEqual(self.client.get(url.path).status_code, 200)

    def test_one_click_post_unsubscribes_without_authentication_or_csrf(self):
        sub = AlertSubscription.objects.create(user=self.user, source=self.nbe)
        other = AlertSubscription.objects.create(user=self.user, source=source("esx"))
        unrelated_user = User.objects.create(
            supabase_id=uuid.uuid4(), email="stay@example.com"
        )
        untouched = AlertSubscription.objects.create(user=unrelated_user)
        client = APIClient(enforce_csrf_checks=True)

        response = client.post(
            f"/api/alerts/unsubscribe/{sub.unsubscribe_token}/",
            "List-Unsubscribe=One-Click",
            content_type="application/x-www-form-urlencoded",
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            AlertSubscription.objects.filter(pk__in=[sub.pk, other.pk]).exists()
        )
        self.assertTrue(AlertSubscription.objects.filter(pk=untouched.pk).exists())
        self.assertContains(response, "unsubscribed")

    def test_one_click_post_rejects_invalid_payload_and_token(self):
        sub = AlertSubscription.objects.create(user=self.user, source=self.nbe)
        path = f"/api/alerts/unsubscribe/{sub.unsubscribe_token}/"
        self.assertEqual(self.client.post(path, {}).status_code, 400)
        self.assertTrue(AlertSubscription.objects.filter(pk=sub.pk).exists())
        response = self.client.post(
            "/api/alerts/unsubscribe/unknown/", {"List-Unsubscribe": "One-Click"}
        )
        self.assertEqual(response.status_code, 404)

    def test_human_unsubscribe_cancels_all_email_subscriptions(self):
        sub = AlertSubscription.objects.create(user=self.user, source=self.nbe)
        AlertSubscription.objects.create(user=self.user, source=source("esx"))
        response = self.client.get(f"/api/alerts/unsubscribe/{sub.unsubscribe_token}/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(AlertSubscription.objects.filter(user=self.user).exists())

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
