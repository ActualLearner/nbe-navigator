import uuid

from django.test import TestCase
from rest_framework.test import APIClient

from alerts.models import WatchlistEntry
from documents.tests.factories import create_document, source
from users.models import User


def _user(email: str) -> User:
    return User.objects.create(supabase_id=uuid.uuid4(), email=email)


class WatchlistApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = _user("watcher@example.com")
        self.other_user = _user("other@example.com")
        self.nbe = source("nbe")
        self.doc1 = create_document(
            source=self.nbe,
            title="Directive 01/2026",
            source_url="https://example.com/d1.pdf",
            category="Directives",
        )
        self.doc2 = create_document(
            source=self.nbe,
            title="Directive 02/2026",
            source_url="https://example.com/d2.pdf",
            category="Directives",
        )

    def test_unauthenticated_requests_are_rejected(self):
        res = self.client.get("/api/alerts/watchlist/")
        self.assertEqual(res.status_code, 401)

        res = self.client.post("/api/alerts/watchlist/", {"document_id": self.doc1.id})
        self.assertEqual(res.status_code, 401)

    def test_list_watchlist_entries_empty(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.get("/api/alerts/watchlist/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data, [])

    def test_create_watchlist_entry(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.post(
            "/api/alerts/watchlist/",
            {"document_id": self.doc1.id},
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["document"]["id"], self.doc1.id)
        self.assertEqual(res.data["document"]["title"], "Directive 01/2026")
        self.assertEqual(res.data["document"]["source"], "nbe")
        self.assertTrue(
            WatchlistEntry.objects.filter(user=self.user, document=self.doc1).exists()
        )

    def test_create_watchlist_entry_idempotent(self):
        self.client.force_authenticate(user=self.user)
        entry = WatchlistEntry.objects.create(user=self.user, document=self.doc1)

        res = self.client.post(
            "/api/alerts/watchlist/",
            {"document_id": self.doc1.id},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["id"], entry.id)
        self.assertEqual(
            WatchlistEntry.objects.filter(user=self.user, document=self.doc1).count(),
            1,
        )

    def test_create_watchlist_entry_invalid_document_returns_400(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.post(
            "/api/alerts/watchlist/",
            {"document_id": 999999},
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        detail = res.data.get("detail", res.data)
        self.assertIn("document_id", detail)

    def test_delete_watchlist_entry(self):
        self.client.force_authenticate(user=self.user)
        entry = WatchlistEntry.objects.create(user=self.user, document=self.doc1)

        res = self.client.delete(f"/api/alerts/watchlist/{entry.id}/")
        self.assertEqual(res.status_code, 204)
        self.assertFalse(WatchlistEntry.objects.filter(id=entry.id).exists())

    def test_cannot_delete_another_users_watchlist_entry(self):
        self.client.force_authenticate(user=self.user)
        other_entry = WatchlistEntry.objects.create(
            user=self.other_user, document=self.doc1
        )

        res = self.client.delete(f"/api/alerts/watchlist/{other_entry.id}/")
        self.assertEqual(res.status_code, 404)
        self.assertTrue(WatchlistEntry.objects.filter(id=other_entry.id).exists())

    def test_user_isolation_in_listing(self):
        WatchlistEntry.objects.create(user=self.user, document=self.doc1)
        WatchlistEntry.objects.create(user=self.other_user, document=self.doc2)

        self.client.force_authenticate(user=self.user)
        res = self.client.get("/api/alerts/watchlist/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data), 1)
        self.assertEqual(res.data[0]["document"]["id"], self.doc1.id)
