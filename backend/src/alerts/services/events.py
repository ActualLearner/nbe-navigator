"""Alert event capture (#77, #188).

Called from the harvest pipeline when a Document is first created, updated,
or detected to amend an existing directive. Idempotent by constraints.
Suppressed entirely while the source's initial backfill is incomplete.
"""

from __future__ import annotations

import logging
import re

from django.db import transaction
from django.db.models import Q

from alerts.models import AlertEvent
from documents.models import Source

logger = logging.getLogger(__name__)

DIRECTIVE_CODE_RE = re.compile(r"\b([A-Z]{2,6}/\d{1,4}/\d{2,4})\b", re.IGNORECASE)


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


def record_document_update_event(
    document, content_hash: str | None = None
) -> AlertEvent | None:
    """Record an alert event when an existing document's content is updated."""
    source_id = document.source_id
    if not Source.objects.filter(pk=source_id, backfill_completed=True).exists():
        return None
    hash_val = content_hash or getattr(document, "content_hash", "") or ""
    with transaction.atomic():
        event, created = AlertEvent.objects.get_or_create(
            source_id=source_id,
            document=document,
            event_type=AlertEvent.EventType.UPDATED_IN_SOURCE,
            content_hash=hash_val,
            amended_document=None,
        )
    if created:
        logger.info("Alert update event recorded: %s (hash=%s)", event, hash_val)
    return event


def record_document_amendment_event(new_doc, target_doc) -> AlertEvent | None:
    """Record an alert event when new_doc amends target_doc."""
    source_id = new_doc.source_id
    if not Source.objects.filter(pk=source_id, backfill_completed=True).exists():
        return None
    with transaction.atomic():
        event, created = AlertEvent.objects.get_or_create(
            source_id=source_id,
            document=new_doc,
            amended_document=target_doc,
            event_type=AlertEvent.EventType.AMENDS_WATCHED,
        )
    if created:
        logger.info("Alert amendment event recorded: %s amends %s", new_doc, target_doc)
    return event


def detect_and_record_amendments(document) -> list[AlertEvent]:
    """Detect if a newly published document amends any existing documents.

    Matches referenced directive codes or titles of existing documents in the
    same source when the new document indicates an amendment.
    """
    from documents.models import Document

    title = (document.title or "").strip()
    filename = (document.filename or "").strip()
    combined_text = f"{title} {filename}".lower()

    if "amend" not in combined_text:
        return []

    events = []
    matched_doc_ids = set()

    # Match explicit directive codes, e.g. SBB/78/2021, FXD/01/2024
    codes = DIRECTIVE_CODE_RE.findall(f"{title} {filename}")
    for code in codes:
        candidates = (
            Document.objects.without_text()
            .filter(source_id=document.source_id)
            .exclude(pk=document.pk)
            .filter(
                Q(title__icontains=code)
                | Q(filename__icontains=code)
                | Q(source_url__icontains=code)
            )
        )
        for candidate in candidates:
            if candidate.pk not in matched_doc_ids:
                matched_doc_ids.add(candidate.pk)
                ev = record_document_amendment_event(document, candidate)
                if ev:
                    events.append(ev)

    # Match title pattern "Amendment to <Target Directive Title>"
    match = re.search(
        r"(?:amendment to(?: the)?|to amend(?: the)?)\s+([^,\.\(\)]+)",
        title,
        re.IGNORECASE,
    )
    if match:
        phrase = match.group(1).strip()
        # The regex stops at '.' so "Amendment to Directive No. SBB/78/2021"
        # yields phrase="Directive No" — generic enough to match every directive.
        # Strip trailing stopword tokens, then require at least one specific token
        # (≥4 chars, not a common filler word) before doing a DB query.
        _STOPWORDS = {
            "no",
            "no.",
            "the",
            "a",
            "an",
            "of",
            "to",
            "and",
            "or",
            "directive",
            "regulation",
            "circular",
            "policy",
            "guideline",
        }
        tokens = phrase.split()
        while tokens and tokens[-1].lower().rstrip(".") in _STOPWORDS:
            tokens.pop()
        phrase = " ".join(tokens).strip()
        specific = [
            t for t in tokens if len(t) >= 4 and t.lower().rstrip(".") not in _STOPWORDS
        ]
        if len(phrase) >= 5 and specific:
            candidates = (
                Document.objects.without_text()
                .filter(source_id=document.source_id)
                .exclude(pk=document.pk)
                .filter(title__icontains=phrase)
            )
            for candidate in candidates:
                if candidate.pk not in matched_doc_ids:
                    matched_doc_ids.add(candidate.pk)
                    ev = record_document_amendment_event(document, candidate)
                    if ev:
                        events.append(ev)

    return events
