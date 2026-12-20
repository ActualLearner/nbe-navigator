import uuid

from django.db import IntegrityError, transaction
from django.test import TestCase

from alerts.models import AlertDelivery, AlertEvent, AlertSubscription
from documents.tests.factories import create_document, source
from users.models import User


def _user(email: str) -> User:
    return User.objects.create(supabase_id=uuid.uuid4(), email=email)


class AlertSubscriptionTests(TestCase):
    def test_subscription_defaults_and_token(self):
        user = _user("a@example.com")

        sub = AlertSubscription.objects.create(user=user, source=source("nbe"))

        self.assertEqual(sub.status_label, "nbe")
        # Token is auto-generated and unique per subscription.
        other = AlertSubscription.objects.create(user=_user("b@example.com"))
        self.assertNotEqual(sub.unsubscribe_token, other.unsubscribe_token)
        sub.refresh_from_db()
        self.assertNotEqual(sub.unsubscribe_token, "")
        self.assertLessEqual(len(sub.unsubscribe_token), 64)

    def test_unique_per_user_per_source(self):
        user = _user("a@example.com")
        AlertSubscription.objects.create(user=user, source=source("nbe"))

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AlertSubscription.objects.create(user=user, source=source("nbe"))

    def test_all_sources_subscription_is_null_source(self):
        user = _user("a@example.com")
        sub = AlertSubscription.objects.create(user=user)

        self.assertIsNone(sub.source)
        self.assertEqual(sub.status_label, "all sources")

        # Only one all-sources subscription per user.
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AlertSubscription.objects.create(user=user)

    def test_different_users_can_subscribe_to_same_source(self):
        AlertSubscription.objects.create(
            user=_user("a@example.com"), source=source("nbe")
        )
        AlertSubscription.objects.create(
            user=_user("b@example.com"), source=source("nbe")
        )

        self.assertEqual(AlertSubscription.objects.count(), 2)


class AlertEventTests(TestCase):
    def test_event_one_per_source_document(self):
        nbe = source("nbe")
        doc = create_document(source=nbe, source_url="https://example.com/x.pdf")

        event = AlertEvent.objects.create(source=nbe, document=doc)

        self.assertEqual(str(event), f"New document in {nbe.slug}: {doc}")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AlertEvent.objects.create(source=nbe, document=doc)

    def test_deleting_document_removes_its_events(self):
        doc = create_document(source_url="https://example.com/y.pdf")
        event = AlertEvent.objects.create(source=doc.source, document=doc)
        user = _user("a@example.com")
        delivery = AlertDelivery.objects.create(event=event, user=user)

        doc.delete()

        self.assertFalse(AlertEvent.objects.filter(pk=event.pk).exists())
        self.assertFalse(AlertDelivery.objects.filter(pk=delivery.pk).exists())


class AlertDeliveryTests(TestCase):
    def setUp(self):
        doc = create_document(source_url="https://example.com/z.pdf")
        self.event = AlertEvent.objects.create(source=doc.source, document=doc)

    def test_delivery_defaults_to_pending(self):
        delivery = AlertDelivery.objects.create(
            event=self.event, user=_user("a@example.com")
        )

        self.assertEqual(delivery.status, AlertDelivery.Status.PENDING)
        self.assertIsNone(delivery.sent_at)
        self.assertIn("pending", str(delivery))

    def test_status_choices(self):
        self.assertEqual(
            set(AlertDelivery.Status.values), {"pending", "sending", "sent", "failed"}
        )

    def test_delivery_idempotent_on_event_user(self):
        user = _user("a@example.com")
        AlertDelivery.objects.create(event=self.event, user=user)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AlertDelivery.objects.create(event=self.event, user=user)

    def test_same_event_can_deliver_to_multiple_users(self):
        AlertDelivery.objects.create(event=self.event, user=_user("a@example.com"))
        AlertDelivery.objects.create(event=self.event, user=_user("b@example.com"))

        self.assertEqual(self.event.deliveries.count(), 2)
