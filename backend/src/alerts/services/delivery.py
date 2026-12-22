"""Alert delivery (#78, #188): one email per person per run (D10).

Outbox semantics: a delivery is keyed on (event, user), so a run repeated or
overlapping can never send twice. ``sent`` rows are final; ``failed`` ones are tried
again by the next run. People who unsubscribed since are dropped.

A delivery is both a line in the email and an entry in the site's notifications.
"""

from __future__ import annotations

import logging
from collections import Counter

from django.db import transaction
from django.db.models import Exists, OuterRef, Q, QuerySet
from django.utils import timezone

from alerts.models import AlertDelivery, AlertEvent, AlertSubscription, WatchlistEntry
from alerts.services.events import news, record_law_changes
from alerts.services.mailer import send_alert_digest

logger = logging.getLogger(__name__)

Status = AlertDelivery.Status
_CHANGES = AlertEvent.EventType.AMENDS_WATCHED


def _create_deliveries(new: QuerySet[AlertEvent]) -> int:
    """One row per event and person who asked for it before it happened."""
    changes = AlertEvent.objects.filter(
        event_type=_CHANGES, document__in=new.values("document")
    )
    wanted = {
        (event.pk, user_id)
        for event in new
        for user_id in AlertSubscription.objects.filter(
            Q(source=event.source_id) | Q(source=None), created_at__lte=event.created_at
        ).values_list("user_id", flat=True)
    } | {
        (event.pk, user_id)
        for event in changes
        for user_id in WatchlistEntry.objects.filter(
            document=event.amended_document_id, created_at__lte=event.created_at
        ).values_list("user_id", flat=True)
    }
    before = AlertDelivery.objects.count()
    AlertDelivery.objects.bulk_create(
        [AlertDelivery(event_id=event, user_id=user) for event, user in sorted(wanted)],
        ignore_conflicts=True,
    )
    return AlertDelivery.objects.count() - before


def _due() -> QuerySet[AlertDelivery]:
    return AlertDelivery.objects.filter(status__in=[Status.PENDING, Status.FAILED])


def _drop_unwanted(due: QuerySet[AlertDelivery]) -> int:
    """Forget what someone unsubscribed from, or stopped following, meanwhile."""
    subscribed = AlertSubscription.objects.filter(
        Q(source=OuterRef("event__source")) | Q(source=None), user=OuterRef("user")
    )
    followed = WatchlistEntry.objects.filter(
        document=OuterRef("event__amended_document"), user=OuterRef("user")
    )
    unwanted = due.exclude(
        (~Q(event__event_type=_CHANGES) & Exists(subscribed))
        | (Q(event__event_type=_CHANGES) & Exists(followed))
    )
    return unwanted.delete()[0]


@transaction.atomic
def _send_to(user_id: int) -> Counter[str]:
    """Send one person everything that is due, in one email.

    The claim and the final state commit together. The UPDATE locks the rows, so a
    second run waits here and then finds nothing due; a run that dies releases them.
    """
    due = _due().filter(user=user_id)
    result = Counter(dropped=_drop_unwanted(due))
    if not due.update(status=Status.SENDING):
        return result
    claimed = AlertDelivery.objects.filter(user=user_id, status=Status.SENDING)
    deliveries = list(
        claimed.select_related(
            "user", "event__source", "event__document", "event__amended_document"
        ).defer(
            "event__document__extracted_markdown",
            "event__amended_document__extracted_markdown",
        )
    )
    try:
        send_alert_digest(deliveries[0].user, [d.event for d in deliveries])
    except Exception as exc:
        logger.warning("Alert email to user %s failed: %s", user_id, exc)
        claimed.update(status=Status.FAILED, error=str(exc)[:500])
        result["failed"] = len(deliveries)
    else:
        claimed.update(status=Status.SENT, sent_at=timezone.now(), error="")
        result["sent"] = len(deliveries)
        result["emails"] = 1
    return result


def process_alert_deliveries() -> dict[str, int]:
    """Tell everyone who asked about what is new; returns observable counters."""
    new = news()
    record_law_changes(new)
    result = Counter(
        created=_create_deliveries(new), sent=0, failed=0, dropped=0, emails=0
    )
    for user_id in set(_due().values_list("user_id", flat=True)):
        result.update(_send_to(user_id))
    return dict(result)
