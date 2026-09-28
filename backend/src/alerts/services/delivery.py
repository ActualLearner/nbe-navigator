"""Alert delivery pipeline (#78): turn AlertEvents into sent emails.

Outbox semantics (D10): deliveries are keyed on (event, user), so re-running
this function can never double-email. ``sent`` rows are final; ``pending`` and
``failed`` rows retry. Deliveries whose user has unsubscribed since the event
are dropped — an unsubscribed user must never receive email.
"""

import logging

from alerts.models import AlertDelivery, AlertEvent, AlertSubscription, WatchlistEntry
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

logger = logging.getLogger(__name__)


def _matching_subscriptions(event: AlertEvent):
    """Subscriptions whose scope covers this event's source."""
    return AlertSubscription.objects.filter(
        Q(source=event.source) | Q(source__isnull=True),
        created_at__lte=event.created_at,
    )


def _create_pending_deliveries() -> int:
    created = 0
    events = AlertEvent.objects.exclude(
        Exists(AlertDelivery.objects.filter(event=OuterRef("pk")))
    ).select_related("source", "document")
    for event in events.iterator():
        # get_or_create keeps overlapping runs idempotent on (event, user).
        for subscription in _matching_subscriptions(event).select_related("user"):
            _, was_created = AlertDelivery.objects.get_or_create(
                event=event, user=subscription.user
            )
            created += 1 if was_created else 0
        watchers = WatchlistEntry.objects.filter(
            document=event.document,
            created_at__lte=event.created_at,
        ).select_related("user")
        for entry in watchers:
            _, was_created = AlertDelivery.objects.get_or_create(
                event=event, user=entry.user
            )
            created += 1 if was_created else 0
    return created


def _drop_unsubscribed_deliveries() -> int:
    stale = AlertDelivery.objects.filter(status__in=["pending", "failed"]).exclude(
        Exists(
            AlertSubscription.objects.filter(
                Q(source=OuterRef("event__source")) | Q(source__isnull=True),
                user=OuterRef("user"),
            )
        )
        | Exists(
            WatchlistEntry.objects.filter(
                document=OuterRef("event__document"),
                user=OuterRef("user"),
            )
        )
    )
    return stale.delete()[0]


def process_alert_deliveries() -> dict:
    """Send every due alert delivery; returns observable counters (PRD §12)."""
    created = _create_pending_deliveries()
    dropped = _drop_unsubscribed_deliveries()

    sent = failed = 0
    due = AlertDelivery.objects.filter(status__in=["pending", "failed"]).select_related(
        "event", "event__source", "event__document", "user"
    )

    from alerts.services.mailer import send_document_alert

    for delivery in due.iterator():
        matching = (
            _matching_subscriptions(delivery.event).filter(user=delivery.user).first()
        )
        is_watched = WatchlistEntry.objects.filter(
            document=delivery.event.document, user=delivery.user
        ).exists()
        if matching is None and not is_watched:
            delivery.delete()
            continue
        try:
            send_document_alert(delivery.event.document, matching, delivery.user.email)
            delivery.status = AlertDelivery.Status.SENT
            delivery.sent_at = timezone.now()
            delivery.error = ""
            sent += 1
        except Exception as exc:
            logger.warning("Alert delivery %s failed: %s", delivery.pk, exc)
            delivery.status = AlertDelivery.Status.FAILED
            delivery.error = str(exc)[:500]
            failed += 1
        delivery.save(update_fields=["status", "sent_at", "error"])

    return {"created": created, "sent": sent, "failed": failed, "dropped": dropped}
