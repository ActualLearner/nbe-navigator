"""Files an institution uploads again under a new address.

The library keeps one entry per law. The entry people know (its id, dates, summary
and saved copies) moves to the new address and takes over the new text. The row that
was registered for the new address stays as a duplicate under the old one, so that a
listing which still shows the old address does not register it again.
"""

from __future__ import annotations

import logging
from collections import Counter

from asgiref.sync import async_to_sync
from django.db import transaction

from core.vector_store import get_vector_store
from documents.models import Document

logger = logging.getLogger(__name__)

# Share of the words two uploads of one file have in common. An Amharic version, a
# guideline to a directive or another reading of a scan stays below it.
SAME_FILE = 0.95

_FROM_THE_NEW_FILE = (
    "source_url",
    "source_page",
    "filename",
    "title",
    "original_title",
    "category",
    "extracted_markdown",
    "english_extracted",
    "ocr_at",
    "repeals",
    "amends",
)


def _same_file(one: str, other: str) -> bool:
    words, other_words = Counter(one.split()), Counter(other.split())
    longest = max(words.total(), other_words.total())
    return longest > 0 and (words & other_words).total() / longest >= SAME_FILE


def earlier_entry(document: Document) -> Document | None:
    """The oldest entry of the library that is the same file as ``document``."""
    if not document.reference or not document.extracted_markdown:
        return None
    candidates = (
        Document.objects.publications()
        .filter(
            source=document.source_id, reference=document.reference, pk__lt=document.pk
        )
        .exclude(extracted_markdown=None)
        .order_by("pk")
    )
    return next(
        (
            entry
            for entry in candidates
            if _same_file(entry.extracted_markdown or "", document.extracted_markdown)
        ),
        None,
    )


def merge_republished(document: Document) -> Document | None:
    """Move the earlier entry of the same file, if any, to ``document``'s address.

    Returns the entry that stays in the library, or None when nothing was merged.
    """
    entry = earlier_entry(document)
    if entry is None:
        return None
    old_url, new_url = entry.source_url, document.source_url

    if document.embedded:
        async_to_sync(_forget)(old_url)
        entry.rough_vectors = document.rough_vectors
    else:
        async_to_sync(_move)(old_url, new_url)
        if entry.extracted_markdown != document.extracted_markdown:
            # The vectors are of the earlier text: redo them when nothing waits.
            entry.rough_vectors = entry.embedded
    entry.embedded = entry.embedded or document.embedded
    for name in _FROM_THE_NEW_FILE:
        setattr(entry, name, getattr(document, name))

    with transaction.atomic():
        # Addresses are unique, so the row that gives one up goes first.
        Document.objects.filter(pk=document.pk).update(source_url=f"{old_url}#moved")
        entry.save(
            update_fields=[
                *_FROM_THE_NEW_FILE,
                "embedded",
                "rough_vectors",
                "updated_at",
            ]
        )
        Document.objects.filter(pk=document.pk).update(
            source_url=old_url,
            doc_kind=Document.DocKind.DUPLICATE,
            extracted_markdown="",
            embedded=False,
            rough_vectors=False,
        )
    logger.info(
        "Document %s moved to %s; %s is a duplicate", entry.pk, new_url, document.pk
    )
    return entry


async def _forget(source_url: str) -> None:
    await (await get_vector_store()).adelete_by_source_url(source_url)


async def _move(old_url: str, new_url: str) -> None:
    await (await get_vector_store()).amove_source_url(old_url, new_url)
