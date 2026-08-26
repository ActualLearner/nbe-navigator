"""Alert event capture (#77).

Called from the harvest pipeline when a Document is first created. Idempotent
by unique constraint — re-registration or retries can never double-record an
event. Suppressed entirely while the source's initial backfill is incomplete.
"""

import logging

from alerts.models import AlertEvent
from django.db import transaction
from documents.models import Source

logger = logging.getLogger(__name__)


def record_new_document_event(document) -> AlertEvent | None:
    """Record one 'new document detected' event for a newly-inserted document.

    Returns the event, or None when suppressed (source still in backfill).
    Never raises for suppression reasons; unexpected DB errors propagate to
    the caller's wrapper so harvest stays in charge of error policy.
    """
    source_id = document.source_id
    # Read the flag from the DB — the caller's Source object may be stale.
    if not Source.objects.filter(pk=source_id, backfill_completed=True).exists():
        return None
    with transaction.atomic():
        event, created = AlertEvent.objects.get_or_create(
            source_id=source_id,
            document=document,
        )
    if created:
        logger.info("Alert event recorded: %s", event)
    return event
