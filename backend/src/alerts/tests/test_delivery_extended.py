import uuid
from unittest.mock import patch

from alerts.models import AlertDelivery, AlertEvent, WatchlistEntry
from alerts.services.delivery import process_alert_deliveries
from django.core import mail
from django.test import TestCase, override_settings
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
        self.doc = create_document(
            source=self.nbe,
            title="Watched Directive 01/2026",
            source_url="https://example.com/watched1.pdf",
            category="Directives",
        )

    def test_watchlist_notification_triggers_without_source_subscription(self):
        watcher = _user("watcher@example.com")
        WatchlistEntry.objects.create(user=watcher, document=self.doc)

        event = AlertEvent.objects.create(
            source=self.nbe,
            document=self.doc,
            event_type="amends_watched",
        )

        result = process_alert_deliveries()

        self.assertEqual(result["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertEqual(msg.to, ["watcher@example.com"])
        self.assertIn("Watched Directive 01/2026", msg.subject)

        delivery = AlertDelivery.objects.get(event=event, user=watcher)
        self.assertEqual(delivery.status, AlertDelivery.Status.SENT)
        self.assertIsNotNone(delivery.sent_at)
        self.assertIsNone(delivery.read_at)

    def test_idempotency_prevents_duplicate_deliveries_and_emails(self):
        watcher = _user("idempotent@example.com")
        WatchlistEntry.objects.create(user=watcher, document=self.doc)
        event = AlertEvent.objects.create(source=self.nbe, document=self.doc)

        # First run creates delivery and sends email
        res1 = process_alert_deliveries()
        self.assertEqual(res1["created"], 1)
        self.assertEqual(res1["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)

        # Second run should do nothing (zero new deliveries, zero duplicate sends)
        res2 = process_alert_deliveries()
        self.assertEqual(res2["created"], 0)
        self.assertEqual(res2["sent"], 0)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(
            AlertDelivery.objects.filter(event=event, user=watcher).count(), 1
        )

    def test_retry_behavior_on_delivery_failure(self):
        watcher = _user("retry_user@example.com")
        WatchlistEntry.objects.create(user=watcher, document=self.doc)
        event = AlertEvent.objects.create(source=self.nbe, document=self.doc)

        # First attempt fails due to simulated transient error
        with patch(
            "alerts.services.mailer.send_alert_email",
            side_effect=RuntimeError("connection timed out"),
        ):
            res_fail = process_alert_deliveries()

        self.assertEqual(res_fail["failed"], 1)
        self.assertEqual(len(mail.outbox), 0)

        delivery = AlertDelivery.objects.get(event=event, user=watcher)
        self.assertEqual(delivery.status, AlertDelivery.Status.FAILED)
        self.assertIn("connection timed out", delivery.error)

        # Second attempt succeeds and updates status
        res_success = process_alert_deliveries()
        self.assertEqual(res_success["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)

        delivery.refresh_from_db()
        self.assertEqual(delivery.status, AlertDelivery.Status.SENT)
        self.assertEqual(delivery.error, "")

    def test_unwatching_drops_pending_delivery(self):
        watcher = _user("dropped@example.com")
        entry = WatchlistEntry.objects.create(user=watcher, document=self.doc)
        event = AlertEvent.objects.create(source=self.nbe, document=self.doc)

        # Pending delivery is created
        AlertDelivery.objects.create(event=event, user=watcher)

        # User un-watches document before delivery run
        entry.delete()

        result = process_alert_deliveries()
        self.assertEqual(result["dropped"], 1)
        self.assertEqual(result["sent"], 0)
        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(
            AlertDelivery.objects.filter(event=event, user=watcher).exists()
        )
