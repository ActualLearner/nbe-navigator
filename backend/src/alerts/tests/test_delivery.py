"""Delivery pipeline tests (#78). CI makes zero external calls: SMTP is
exercised through Django's locmem backend, never the configured production
backend."""

import uuid
from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from alerts.models import AlertDelivery, AlertEvent, AlertSubscription
from alerts.services.delivery import process_alert_deliveries
from documents.tests.factories import create_document, source
from users.models import User


def _user(email: str) -> User:
    return User.objects.create(supabase_id=uuid.uuid4(), email=email)


def _event(**doc_kwargs) -> AlertEvent:
    src = doc_kwargs.pop("source", None)
    doc = create_document(source=src, **doc_kwargs)
    return AlertEvent.objects.create(source_id=doc.source_id, document=doc)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SITE_URL="https://birrai.tech",
    BACKEND_URL="https://api.example.com",
)
class ProcessAlertDeliveriesTests(TestCase):
    def setUp(self):
        self.nbe = source("nbe")
        self.esx = source("esx")

    def test_sends_one_email_per_pending_delivery(self):
        subscriber = _user("sub@example.com")
        AlertSubscription.objects.create(user=subscriber, source=self.nbe)
        event = _event(source=self.nbe, source_url="https://example.com/a.pdf")

        result = process_alert_deliveries()

        self.assertEqual(result["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["sub@example.com"])
        self.assertIn(self.nbe.name, message.subject)
        self.assertIn(event.document.filename, message.subject)
        delivery = AlertDelivery.objects.get(event=event, user=subscriber)
        self.assertEqual(delivery.status, AlertDelivery.Status.SENT)
        self.assertIsNotNone(delivery.sent_at)

    def test_email_contains_links_and_details(self):
        subscriber = _user("links@example.com")
        sub = AlertSubscription.objects.create(user=subscriber, source=self.nbe)
        doc = create_document(
            source=self.nbe,
            source_url="https://nbe.gov.et/f/b.pdf",
            category="Directives",
            publication_date=timezone.now().date(),
            summary="Two sentence summary.",
        )
        AlertEvent.objects.create(source=self.nbe, document=doc)

        process_alert_deliveries()

        message = mail.outbox[0]
        detail_url = f"https://birrai.tech/documents/{doc.id}/"
        unsubscribe_url = (
            f"https://api.example.com/api/alerts/unsubscribe/{sub.unsubscribe_token}/"
        )
        html = message.alternatives[0][0]
        for fragment in (
            detail_url,
            unsubscribe_url,
            "https://nbe.gov.et/f/b.pdf",
            "Directives",
            "Two sentence summary.",
        ):
            self.assertIn(fragment, html)
            self.assertIn(fragment, message.body)
        # Bulk-sender requirement (#79).
        self.assertIn(unsubscribe_url, message.extra_headers["List-Unsubscribe"])
        self.assertEqual(
            message.extra_headers["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click"
        )

    def test_delivers_to_all_sources_subscribers_for_any_source(self):
        watcher = _user("all@example.com")
        AlertSubscription.objects.create(user=watcher, source=None)
        nbe_event = _event(source=self.nbe, source_url="https://example.com/n.pdf")
        esx_event = _event(source=self.esx, source_url="https://example.com/e.pdf")

        result = process_alert_deliveries()

        self.assertEqual(result["sent"], 2)
        self.assertEqual(AlertDelivery.objects.filter(user=watcher).count(), 2)
        self.assertNotEqual(nbe_event.pk, esx_event.pk)

    def test_no_email_without_subscription(self):
        _event(source=self.nbe, source_url="https://example.com/x.pdf")

        result = process_alert_deliveries()

        self.assertEqual(result["sent"], 0)
        self.assertEqual(mail.outbox, [])
        self.assertEqual(AlertDelivery.objects.count(), 0)

    def test_unsubscribed_user_never_receives(self):
        subscriber = _user("gone@example.com")
        sub = AlertSubscription.objects.create(user=subscriber, source=self.nbe)
        event = _event(source=self.nbe, source_url="https://example.com/y.pdf")
        AlertDelivery.objects.create(event=event, user=subscriber)
        sub.delete()

        result = process_alert_deliveries()

        self.assertEqual(result["sent"], 0)
        self.assertEqual(mail.outbox, [])
        self.assertFalse(AlertDelivery.objects.filter(pk=event.pk).exists())

    def test_events_before_subscription_are_not_backfilled(self):
        subscriber = _user("late@example.com")
        old_event = _event(source=self.nbe, source_url="https://example.com/o.pdf")
        AlertEvent.objects.filter(pk=old_event.pk).update(
            created_at=timezone.now() - timedelta(days=7)
        )
        AlertSubscription.objects.create(user=subscriber, source=self.nbe)

        process_alert_deliveries()

        self.assertFalse(
            AlertDelivery.objects.filter(event=old_event, user=subscriber).exists()
        )
        self.assertEqual(mail.outbox, [])

    def test_rerun_never_resends_sent_deliveries(self):
        subscriber = _user("idem@example.com")
        AlertSubscription.objects.create(user=subscriber, source=self.nbe)
        _event(source=self.nbe, source_url="https://example.com/r.pdf")

        first = process_alert_deliveries()
        sent_count_first = len(mail.outbox)
        second = process_alert_deliveries()

        self.assertEqual(first["sent"], 1)
        self.assertEqual(second["sent"], 0)
        self.assertEqual(len(mail.outbox), sent_count_first)

    def test_overlapping_processor_cannot_send_claimed_delivery(self):
        subscriber = _user("overlap@example.com")
        AlertSubscription.objects.create(user=subscriber, source=self.nbe)
        event = _event(source=self.nbe, source_url="https://example.com/overlap.pdf")
        overlapping_results = []
        calls = []

        def overlapping_send(*args):
            calls.append(args)
            if len(calls) == 1:
                self.assertEqual(
                    AlertDelivery.objects.get(event=event).status,
                    AlertDelivery.Status.SENDING,
                )
                overlapping_results.append(process_alert_deliveries())

        with patch(
            "alerts.services.mailer.send_document_alert", side_effect=overlapping_send
        ):
            result = process_alert_deliveries()

        self.assertEqual(len(calls), 1)
        self.assertEqual(result["sent"], 1)
        self.assertEqual(overlapping_results[0]["sent"], 0)
        self.assertEqual(
            AlertDelivery.objects.get(event=event).status, AlertDelivery.Status.SENT
        )

    def test_interrupted_processor_does_not_strand_claim(self):
        subscriber = _user("interrupt@example.com")
        AlertSubscription.objects.create(user=subscriber, source=self.nbe)
        event = _event(source=self.nbe, source_url="https://example.com/interrupt.pdf")

        with patch(
            "alerts.services.mailer.send_document_alert", side_effect=KeyboardInterrupt
        ):
            with self.assertRaises(KeyboardInterrupt):
                process_alert_deliveries()

        self.assertEqual(
            AlertDelivery.objects.get(event=event).status, AlertDelivery.Status.PENDING
        )
        self.assertEqual(process_alert_deliveries()["sent"], 1)

    def test_failed_send_is_recorded_and_retried_next_run(self):
        subscriber = _user("retry@example.com")
        AlertSubscription.objects.create(user=subscriber, source=self.nbe)
        _event(source=self.nbe, source_url="https://example.com/f.pdf")

        with patch(
            "alerts.services.mailer.send_alert_email",
            side_effect=RuntimeError("smtp down"),
        ):
            failed_result = process_alert_deliveries()

        self.assertEqual(failed_result["failed"], 1)
        self.assertEqual(mail.outbox, [])
        delivery = AlertDelivery.objects.get(user=subscriber)
        self.assertEqual(delivery.status, AlertDelivery.Status.FAILED)
        self.assertIn("smtp down", delivery.error)

        retried = process_alert_deliveries()

        self.assertEqual(retried["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, AlertDelivery.Status.SENT)
