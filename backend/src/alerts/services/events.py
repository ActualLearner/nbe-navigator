"""What is worth telling people about (#77, #188).

The harvest records an event when it first registers a file, before anyone has read
it. ``news`` decides later which of those files are news; ``record_law_changes`` then
adds an event for every followed law that one of them replaced or amended.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.db import transaction
from django.db.models import Exists, F, OuterRef, Q, QuerySet
from django.utils import timezone

from alerts.models import AlertEvent, WatchlistEntry
from documents.models import Document, Source
from documents.services.law_status import LawBook

logger = logging.getLogger(__name__)

# Events older than this are settled.
LOOKBACK = timedelta(days=30)
# The title, date and summary come after the file is found, usually in the same run.
WAIT_FOR_SUMMARY = timedelta(hours=6)
# A file the library finds this long after it was issued is history, not news.
NEWS_AGE = timedelta(days=180)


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
            event_type=AlertEvent.EventType.NEW_IN_SOURCE,
            amended_document=None,
        )
    if created:
        logger.info("Alert event recorded: %s", event)
    return event


def news() -> QuerySet[AlertEvent]:
    """New documents of the last weeks that people should hear about."""
    now = timezone.now()
    earlier = Document.objects.publications().filter(
        source=OuterRef("source"), pk__lt=OuterRef("document_id")
    )
    same_law = earlier.exclude(reference="").filter(
        reference=OuterRef("document__reference")
    )
    same_file = earlier.exclude(extracted_markdown="").filter(
        title=OuterRef("document__title"),
        extracted_markdown=OuterRef("document__extracted_markdown"),
    )
    return AlertEvent.objects.filter(
        Q(document__summary__gt="") | Q(created_at__lt=now - WAIT_FOR_SUMMARY),
        Q(document__publication_date=None)
        | Q(document__publication_date__gte=F("created_at") - NEWS_AGE),
        ~Exists(same_law),
        ~Exists(same_file),
        event_type=AlertEvent.EventType.NEW_IN_SOURCE,
        document__doc_kind=Document.DocKind.FILE,
        created_at__gte=now - LOOKBACK,
    )


def record_law_changes(new: QuerySet[AlertEvent]) -> int:
    """Record an event for each followed law that a new document changed."""
    followed = set(WatchlistEntry.objects.values_list("document_id", flat=True))
    found = {event.document_id: event for event in new} if followed else {}
    if not found:
        return 0
    laws = LawBook.load()
    recorded = 0
    for law_id in followed:
        status = laws.status(law_id)
        for later in status.replaced_by + status.amended_by:
            if later.id not in found:
                continue
            origin = found[later.id]
            event, created = AlertEvent.objects.get_or_create(
                source_id=origin.source_id,
                document_id=later.id,
                amended_document_id=law_id,
                event_type=AlertEvent.EventType.AMENDS_WATCHED,
            )
            if created:
                # Dated like the document, so who follows from later on isn't told.
                AlertEvent.objects.filter(pk=event.pk).update(
                    created_at=origin.created_at
                )
                recorded += 1
    return recorded
