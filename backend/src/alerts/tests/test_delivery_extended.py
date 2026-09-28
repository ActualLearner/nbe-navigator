import uuid
from unittest.mock import patch

from alerts.models import AlertDelivery, AlertEvent, AlertSubscription, WatchlistEntry
from alerts.services.delivery import process_alert_deliveries
from alerts.services.events import detect_and_record_amendments
from django.core import mail
from django.test import TestCase, override_settings
from documents.connectors.base import DiscoveredItem
from documents.services.pdf_harvester import register_document
from documents.tests.factories import create_document, source
from users.models import User


def _user(email: str) -> User:
    return User.objects.create(supabase_id=uuid.uuid4(), email=email)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SITE_URL="https://birrai.tech",
)
class WatchlistAndOutboxDeliveryTests(TestCase):
    def setUp(self):
        self.nbe = source("nbe")
        # Ensure backfill is completed so alert events fire
        self.nbe.backfill_completed = True
        self.nbe.save()

        self.doc = create_document(
            source=self.nbe,
            title="Directives No. SBB/78/2021",
            filename="sbb78.pdf",
            source_url="https://example.com/sbb78.pdf",
            category="Directives",
        )

    def test_watchlist_only_creates_in_app_delivery_without_email_opt_in(self):
        # Watching a document without an AlertSubscription must NEVER send email (D12)
        watcher = _user("watcher_only@example.com")
        WatchlistEntry.objects.create(user=watcher, document=self.doc)

        event = AlertEvent.objects.create(
            source=self.nbe,
            document=self.doc,
            event_type=AlertEvent.EventType.UPDATED_IN_SOURCE,
        )

        result = process_alert_deliveries()

        self.assertEqual(result["sent"], 1)
        # Invariant: Zero emails sent for watchlist-only users
        self.assertEqual(len(mail.outbox), 0)

        # In-app delivery exists and is ready for inbox/bell
        delivery = AlertDelivery.objects.get(event=event, user=watcher)
        self.assertEqual(delivery.status, AlertDelivery.Status.SENT)
        self.assertIsNotNone(delivery.sent_at)
        self.assertIsNone(delivery.read_at)

    def test_subscriber_and_watcher_receives_single_email_with_valid_token(
        self,
    ):
        # A user who has an AlertSubscription receives email with token (D11)
        subscriber = _user("subscriber_and_watcher@example.com")
        sub = AlertSubscription.objects.create(user=subscriber, source=self.nbe)
        WatchlistEntry.objects.create(user=subscriber, document=self.doc)

        event = AlertEvent.objects.create(
            source=self.nbe,
            document=self.doc,
            event_type=AlertEvent.EventType.NEW_IN_SOURCE,
        )

        result = process_alert_deliveries()

        self.assertEqual(result["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(
            AlertDelivery.objects.filter(event=event, user=subscriber).count(), 1
        )

        msg = mail.outbox[0]
        self.assertEqual(msg.to, ["subscriber_and_watcher@example.com"])
        self.assertIn("Directives No. SBB/78/2021", msg.subject)

        # Verify tokenized one-click unsubscribe headers and link
        expected_unsub = (
            f"https://birrai.tech/api/alerts/unsubscribe/{sub.unsubscribe_token}/"
        )
        self.assertIn(f"<{expected_unsub}>", msg.extra_headers["List-Unsubscribe"])
        self.assertIn(expected_unsub, msg.body)

    def test_missing_deliveries_created_for_newly_added_watchers(self):
        # An event that already has deliveries for user 1 does NOT skip user 2
        user1 = _user("user1@example.com")
        user2 = _user("user2@example.com")

        WatchlistEntry.objects.create(user=user1, document=self.doc)
        event = AlertEvent.objects.create(
            source=self.nbe,
            document=self.doc,
            event_type=AlertEvent.EventType.NEW_IN_SOURCE,
        )

        # First run creates delivery for user 1
        res1 = process_alert_deliveries()
        self.assertEqual(res1["created"], 1)
        self.assertTrue(AlertDelivery.objects.filter(event=event, user=user1).exists())

        # User 2 watches the document
        WatchlistEntry.objects.create(user=user2, document=self.doc)

        # Second run should find missing delivery for user 2
        res2 = process_alert_deliveries()
        self.assertEqual(res2["created"], 1)
        self.assertTrue(AlertDelivery.objects.filter(event=event, user=user2).exists())

    def test_production_amendment_detection_notifies_watchers_of_original_directive(
        self,
    ):
        # User watches SBB/78/2021
        watcher = _user("amendment_watcher@example.com")
        WatchlistEntry.objects.create(user=watcher, document=self.doc)

        # Harvester discovers a new amendment document
        item = DiscoveredItem(
            source_url="https://example.com/sbb85.pdf",
            title="Directives No. SBB/85/2023 (Amendment to Directive No. SBB/78/2021)",
            category="Directives",
            source_page="https://nbe.gov.et/mandates/directives/",
            upload_year=2023,
            upload_month=4,
            doc_kind="file",
        )
        amendment_doc, created = register_document(item, source=self.nbe)
        self.assertTrue(created)

        # Real production amendment detection runs
        amendment_events = detect_and_record_amendments(amendment_doc)
        self.assertEqual(len(amendment_events), 1)
        amendment_event = amendment_events[0]
        self.assertEqual(
            amendment_event.event_type, AlertEvent.EventType.AMENDS_WATCHED
        )
        self.assertEqual(amendment_event.document, amendment_doc)
        self.assertEqual(amendment_event.amended_document, self.doc)

        # Delivery pipeline runs
        result = process_alert_deliveries()
        self.assertGreaterEqual(result["sent"], 1)

        # Watcher of SBB/78/2021 receives delivery for the amendment
        delivery = AlertDelivery.objects.get(event=amendment_event, user=watcher)
        self.assertEqual(delivery.status, AlertDelivery.Status.SENT)
        self.assertEqual(delivery.event.document.title, amendment_doc.title)

    def test_idempotency_prevents_duplicate_deliveries_and_sends(self):
        subscriber = _user("idempotent@example.com")
        AlertSubscription.objects.create(user=subscriber, source=self.nbe)
        event = AlertEvent.objects.create(
            source=self.nbe,
            document=self.doc,
            event_type=AlertEvent.EventType.NEW_IN_SOURCE,
        )

        res1 = process_alert_deliveries()
        self.assertEqual(res1["created"], 1)
        self.assertEqual(res1["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(
            AlertDelivery.objects.filter(event=event, user=subscriber).count(), 1
        )

        # Second run is completely idempotent
        res2 = process_alert_deliveries()
        self.assertEqual(res2["created"], 0)
        self.assertEqual(res2["sent"], 0)
        self.assertEqual(len(mail.outbox), 1)

    def test_retry_behavior_on_delivery_failure(self):
        subscriber = _user("retry_subscriber@example.com")
        AlertSubscription.objects.create(user=subscriber, source=self.nbe)
        event = AlertEvent.objects.create(
            source=self.nbe,
            document=self.doc,
            event_type=AlertEvent.EventType.NEW_IN_SOURCE,
        )

        # First attempt fails due to simulated mailer exception
        with patch(
            "alerts.services.mailer.send_alert_email",
            side_effect=RuntimeError("connection timed out"),
        ):
            res_fail = process_alert_deliveries()

        self.assertEqual(res_fail["failed"], 1)
        self.assertEqual(len(mail.outbox), 0)

        delivery = AlertDelivery.objects.get(event=event, user=subscriber)
        self.assertEqual(delivery.status, AlertDelivery.Status.FAILED)
        self.assertIn("connection timed out", delivery.error)

        # Second attempt succeeds
        res_success = process_alert_deliveries()
        self.assertEqual(res_success["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)

        delivery.refresh_from_db()
        self.assertEqual(delivery.status, AlertDelivery.Status.SENT)
        self.assertEqual(delivery.error, "")

    def test_unwatching_drops_pending_delivery(self):
        watcher = _user("dropped@example.com")
        entry = WatchlistEntry.objects.create(user=watcher, document=self.doc)
        event = AlertEvent.objects.create(
            source=self.nbe,
            document=self.doc,
            event_type=AlertEvent.EventType.NEW_IN_SOURCE,
        )

        # Create pending delivery
        AlertDelivery.objects.create(event=event, user=watcher)

        # User un-watches document before delivery run
        entry.delete()

        result = process_alert_deliveries()
        self.assertEqual(result["dropped"], 1)
        self.assertEqual(result["sent"], 0)
        self.assertFalse(
            AlertDelivery.objects.filter(event=event, user=watcher).exists()
        )
