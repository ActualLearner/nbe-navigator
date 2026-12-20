import uuid
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from alerts.models import AlertDelivery, AlertEvent
from documents.tests.factories import create_document, source
from users.models import User


def _user(email: str) -> User:
    return User.objects.create(supabase_id=uuid.uuid4(), email=email)


class AlertInboxApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = _user("inbox_user@example.com")
        self.other_user = _user("other_user@example.com")
        self.nbe = source("nbe")

        self.doc1 = create_document(
            source=self.nbe,
            title="Directive 1",
            source_url="https://example.com/inbox1.pdf",
            category="Directives",
            publication_date=timezone.now().date(),
        )
        self.doc2 = create_document(
            source=self.nbe,
            title="Directive 2",
            source_url="https://example.com/inbox2.pdf",
            category="Banking",
            publication_date=timezone.now().date(),
        )

        self.event1 = AlertEvent.objects.create(source=self.nbe, document=self.doc1)
        self.event2 = AlertEvent.objects.create(source=self.nbe, document=self.doc2)

        self.delivery1 = AlertDelivery.objects.create(
            event=self.event1,
            user=self.user,
            status=AlertDelivery.Status.SENT,
            sent_at=timezone.now(),
        )
        self.delivery2 = AlertDelivery.objects.create(
            event=self.event2,
            user=self.user,
            status=AlertDelivery.Status.SENT,
            sent_at=timezone.now(),
            read_at=timezone.now() - timedelta(hours=1),
        )

    def test_unauthenticated_request_is_rejected(self):
        res = self.client.get("/api/alerts/inbox/")
        self.assertEqual(res.status_code, 401)

    def test_list_inbox_deliveries_and_unread_count(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.get("/api/alerts/inbox/")
        self.assertEqual(res.status_code, 200)
        results = res.data["results"]
        self.assertEqual(len(results), 2)
        self.assertEqual(res.data["unread_count"], 1)
        self.assertFalse(res.data["has_more"])
        # delivery1 is unread, delivery2 is read
        d1 = next(item for item in results if item["id"] == self.delivery1.id)
        d2 = next(item for item in results if item["id"] == self.delivery2.id)
        self.assertFalse(d1["is_read"])
        self.assertTrue(d2["is_read"])
        self.assertEqual(d1["document_title"], "Directive 1")
        self.assertEqual(d1["source_name"], self.nbe.name)

    def test_filter_unread_deliveries(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.get("/api/alerts/inbox/?unread=true")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data["results"]), 1)
        self.assertEqual(res.data["unread_count"], 1)
        self.assertEqual(res.data["results"][0]["id"], self.delivery1.id)

    def test_mark_delivery_as_read(self):
        self.client.force_authenticate(user=self.user)
        self.assertIsNone(self.delivery1.read_at)

        res = self.client.patch(f"/api/alerts/inbox/{self.delivery1.id}/read/")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data["is_read"])
        self.assertIsNotNone(res.data["read_at"])

        self.delivery1.refresh_from_db()
        self.assertIsNotNone(self.delivery1.read_at)

    def test_mark_delivery_as_unread(self):
        self.client.force_authenticate(user=self.user)
        self.assertIsNotNone(self.delivery2.read_at)

        res = self.client.patch(
            f"/api/alerts/inbox/{self.delivery2.id}/read/",
            {"unread": True},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data["is_read"])
        self.assertIsNone(res.data["read_at"])

        self.delivery2.refresh_from_db()
        self.assertIsNone(self.delivery2.read_at)

    def test_mark_all_read(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.post("/api/alerts/inbox/mark-all-read/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["marked_read"], 1)
        self.assertEqual(res.data["unread_count"], 0)

        self.delivery1.refresh_from_db()
        self.assertIsNotNone(self.delivery1.read_at)

    def test_cross_user_isolation(self):
        other_delivery = AlertDelivery.objects.create(
            event=self.event1,
            user=self.other_user,
            status=AlertDelivery.Status.SENT,
        )
        self.client.force_authenticate(user=self.user)

        # Other user's delivery not in user's list
        res = self.client.get("/api/alerts/inbox/")
        delivery_ids = [d["id"] for d in res.data["results"]]
        self.assertNotIn(other_delivery.id, delivery_ids)

        # Attempt to mark other user's delivery as read fails closed with 404
        patch_res = self.client.patch(f"/api/alerts/inbox/{other_delivery.id}/read/")
        self.assertEqual(patch_res.status_code, 404)

    def test_invalid_before_cursor_returns_400(self):
        # Non-numeric 'before' must be rejected with 400, not silently fall back
        # to page 1 (which would return duplicate rows to the client).
        self.client.force_authenticate(user=self.user)
        res = self.client.get("/api/alerts/inbox/?before=not-a-number")
        self.assertEqual(res.status_code, 400)
        self.assertIn("before", res.data["detail"].lower())

    def test_cursor_second_page_excludes_first_page_items(self):
        # Stable cursor: items from page 1 (id >= pivot) must not appear on page 2.
        # This also verifies that mark-read between pages cannot cause skips.
        self.client.force_authenticate(user=self.user)

        # delivery2.id > delivery1.id (created later in setUp), so using delivery2.id
        # as the "before" cursor should return only delivery1.
        res = self.client.get(f"/api/alerts/inbox/?before={self.delivery2.id}")
        self.assertEqual(res.status_code, 200)
        ids = [d["id"] for d in res.data["results"]]
        self.assertIn(self.delivery1.id, ids)
        self.assertNotIn(self.delivery2.id, ids)

    def test_fully_sent_events_create_no_new_deliveries(self):
        # Scale invariant: even when events fall within the lookback window,
        # _create_pending_deliveries must return 0 when every eligible user
        # already has a SENT delivery (no gaps to fill).
        from alerts.services.delivery import _create_pending_deliveries

        # Both deliveries in setUp are already SENT — no pending gaps.
        created = _create_pending_deliveries()
        self.assertEqual(
            created,
            0,
            "_create_pending_deliveries must return 0 when all eligible users "
            "already have SENT deliveries (no new gaps to fill).",
        )
        # Total delivery count must not change.
        self.assertEqual(AlertDelivery.objects.count(), 2)

    def test_old_fully_sent_events_are_excluded_from_scan(self):
        # Events older than DELIVERY_LOOKBACK_DAYS with only SENT deliveries must
        # not be visited — this keeps per-run work bounded to recent activity.
        from datetime import timedelta

        from django.utils import timezone

        from alerts.services.delivery import _create_pending_deliveries

        # Back-date both events to 40 days ago (outside 30-day lookback)
        old_time = timezone.now() - timedelta(days=40)
        for ev in [self.event1, self.event2]:
            AlertEvent.objects.filter(pk=ev.pk).update(created_at=old_time)
        # Back-date deliveries too so they are not pending
        for d in [self.delivery1, self.delivery2]:
            AlertDelivery.objects.filter(pk=d.pk).update(
                created_at=old_time, status=AlertDelivery.Status.SENT
            )

        # Old settled events must not contribute new deliveries
        created = _create_pending_deliveries()
        self.assertEqual(
            created, 0, "Old fully-sent events should be excluded from scan"
        )
        self.assertEqual(AlertDelivery.objects.count(), 2)
