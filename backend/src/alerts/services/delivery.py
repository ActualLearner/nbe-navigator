"""Alert delivery pipeline (#78, #188): turn AlertEvents into deliveries.

Outbox semantics (D10): deliveries are keyed on (event, user), so re-running
this function can never double-send. ``sent`` rows are final; ``pending`` and
``failed`` rows retry. Deliveries whose user has unsubscribed since the event
are dropped — an unsubscribed user must never receive email.

Watchlist alerts (#188): users watching a document receive in-app alert
deliveries for new updates or amendments. Users without an active email
AlertSubscription receive in-app alerts ONLY (no unsolicited emails per D12).
"""

from __future__ import annotations

import logging

from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from alerts.models import AlertDelivery, AlertEvent, AlertSubscription, WatchlistEntry

logger = logging.getLogger(__name__)


def _matching_subscriptions(event: AlertEvent):
    """Subscriptions whose scope covers this event's source.

    New documents only per PRD §12.
    """
    if event.event_type != AlertEvent.EventType.NEW_IN_SOURCE:
        return AlertSubscription.objects.none()
    return AlertSubscription.objects.filter(
        Q(source=event.source) | Q(source__isnull=True),
        created_at__lte=event.created_at,
    )


def _create_pending_deliveries() -> int:
    """Create missing AlertDelivery rows for every event that still has gaps.

    Scale bound: we only visit events that are either recent (within
    DELIVERY_LOOKBACK_DAYS) or still have pending/failed delivery rows.
    Events older than the lookback window that have only SENT deliveries are
    considered settled and excluded, so per-run work scales with recent
    activity rather than the full alert history.
    """
    from datetime import timedelta

    from django.utils import timezone

    DELIVERY_LOOKBACK_DAYS = 30
    cutoff = timezone.now() - timedelta(days=DELIVERY_LOOKBACK_DAYS)

    created = 0
    # Include events that are recent OR still have a pending/failed delivery.
    events = (
        AlertEvent.objects.select_related("source", "document", "amended_document")
        .defer("document__extracted_markdown", "amended_document__extracted_markdown")
        .filter(
            Q(created_at__gte=cutoff)
            | Exists(
                AlertDelivery.objects.filter(
                    event=OuterRef("pk"), status__in=["pending", "failed"]
                )
            )
        )
    )
    for event in events.iterator():
        # 1. Eligible subscribers (new documents only)
        eligible_subscribers = _matching_subscriptions(event).values_list(
            "user_id", flat=True
        )

        # 2. Eligible watchers (watching document or amended_document prior to event)
        target_doc_ids = [event.document_id]
        if event.amended_document_id:
            target_doc_ids.append(event.amended_document_id)

        eligible_watchers = WatchlistEntry.objects.filter(
            document_id__in=target_doc_ids,
            created_at__lte=event.created_at,
        ).values_list("user_id", flat=True)

        eligible_user_ids = set(eligible_subscribers) | set(eligible_watchers)
        if not eligible_user_ids:
            continue

        existing_user_ids = set(
            AlertDelivery.objects.filter(event=event).values_list("user_id", flat=True)
        )
        missing_user_ids = eligible_user_ids - existing_user_ids

        for user_id in missing_user_ids:
            _, was_created = AlertDelivery.objects.get_or_create(
                event=event, user_id=user_id
            )
            if was_created:
                created += 1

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
                Q(document=OuterRef("event__document"))
                | Q(document=OuterRef("event__amended_document")),
                user=OuterRef("user"),
                created_at__lte=OuterRef("event__created_at"),
            )
        )
    )
    return stale.delete()[0]


def _deliver_claimed(delivery: AlertDelivery) -> str | None:
    """Claim before sending, including when a competing iterator is stale.

    The claim and final state commit together: a process interruption rolls
    back the claim rather than stranding a row in ``sending``. The conditional
    UPDATE takes a row lock until commit, so another processor waits and then
    observes the final state. SMTP acceptance and database commit still cannot
    form one atomic operation; this prevents overlapping sends, not that crash
    window.
    """
    from alerts.services.mailer import send_document_alert

    with transaction.atomic():
        claimed = AlertDelivery.objects.filter(
            pk=delivery.pk,
            status__in=[AlertDelivery.Status.PENDING, AlertDelivery.Status.FAILED],
        ).update(status=AlertDelivery.Status.SENDING)
        if not claimed:
            return None

        matching = (
            _matching_subscriptions(delivery.event).filter(user=delivery.user).first()
        )
        target_doc_ids = [delivery.event.document_id]
        if delivery.event.amended_document_id:
            target_doc_ids.append(delivery.event.amended_document_id)

        is_watched = WatchlistEntry.objects.filter(
            document_id__in=target_doc_ids,
            user=delivery.user,
            created_at__lte=delivery.event.created_at,
        ).exists()

        if matching is None and not is_watched:
            delivery.delete()
            return "dropped"

        if matching is not None:
            # User opted into email alerts: send via mailer with valid unsubscribe token
            try:
                send_document_alert(
                    delivery.event.document, matching, delivery.user.email
                )
                delivery.status = AlertDelivery.Status.SENT
                delivery.sent_at = timezone.now()
                delivery.error = ""
            except Exception as exc:
                logger.warning("Alert delivery %s failed: %s", delivery.pk, exc)
                delivery.status = AlertDelivery.Status.FAILED
                delivery.error = str(exc)[:500]
        else:
            # User only watches the document (in-app alert, no email subscription):
            # Do NOT send email (D12). Mark as delivered for the in-app inbox/bell.
            delivery.status = AlertDelivery.Status.SENT
            delivery.sent_at = timezone.now()
            delivery.error = ""

        delivery.save(update_fields=["status", "sent_at", "error"])
        return delivery.status


def process_alert_deliveries() -> dict:
    """Send every due alert delivery; returns observable counters (PRD §12)."""
    result = {
        "created": _create_pending_deliveries(),
        "sent": 0,
        "failed": 0,
        "dropped": _drop_unsubscribed_deliveries(),
    }
    due = (
        AlertDelivery.objects.filter(status__in=["pending", "failed"])
        .select_related(
            "event",
            "event__source",
            "event__document",
            "event__amended_document",
            "user",
        )
        .defer(
            "event__document__extracted_markdown",
            "event__amended_document__extracted_markdown",
        )
    )
    for delivery in due.iterator():
        outcome = _deliver_claimed(delivery)
        if outcome:
            result[outcome] += 1

    return result
