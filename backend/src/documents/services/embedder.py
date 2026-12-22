from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from math import ceil
from typing import Any
from zoneinfo import ZoneInfo

from asgiref.sync import sync_to_async
from django.conf import settings
from django.db.models import F
from django.utils import timezone

from core.document import Chunk
from core.vector_store import VectorAdapter, get_vector_store
from documents.models import Document, EmbeddingUsage
from documents.services.chunking import split_markdown
from documents.services.errors import (
    DailyQuotaError,
    EmbeddingDeferred,
    EmbeddingTooLarge,
)
from documents.services.language_filter import has_english

CHUNKS_PER_BATCH = 20
# While documents wait for their first vectors, this many neighbouring chunks share
# one: the provider limits texts per day, not their length (ADR 0006).
ROUGH_CHUNKS_PER_VECTOR = 4
_PACIFIC = ZoneInfo("America/Los_Angeles")
_RETRY_TEXT_DELAY = re.compile(r"please retry in\s+([0-9]+(?:\.[0-9]+)?)s", re.I)
_RETRY_DELAY_FIELD = re.compile(
    r"retrydelay['\"]?\s*[:=]\s*['\"]?([0-9]+(?:\.[0-9]+)?)s", re.I
)

logger = logging.getLogger(__name__)


def quota_scope(exc: BaseException) -> str | None:
    """Classify an embedding error as daily, per-minute, other rate-limit, or not one."""
    text = str(exc).lower()
    rate_limited = (
        getattr(exc, "code", None) == 429
        or "resource_exhausted" in text
        or "429" in text
        or "quota" in text
    )
    if not rate_limited:
        return None
    if "per day" in text or "perday" in text or "daily" in text:
        return "day"
    if "per minute" in text or "perminute" in text:
        return "minute"
    return "other"


def retry_delay_seconds(exc: BaseException) -> float | None:
    """Read the provider's retry hint from prose first, then structured details."""
    text = str(exc)
    match = _RETRY_TEXT_DELAY.search(text)
    if match is None:
        match = _RETRY_DELAY_FIELD.search(text)
    if match is None:
        return None
    return float(match.group(1))


def pacific_today(now: datetime | None = None) -> date:
    """Return the current date in the provider's Los Angeles quota timezone."""
    current = now if now is not None else timezone.now()
    return current.astimezone(_PACIFIC).date()


@dataclass
class EmbedPass:
    """Cross-loop pacing, daily vector budget, and deadline for one embed pass.

    Pacing counts chunks, because the provider also limits tokens per minute.
    """

    chunks_per_minute: int
    daily_budget: int
    deadline: float
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], Any] = asyncio.sleep
    _next_slot: float = field(default=0.0, init=False, repr=False)

    @classmethod
    def from_settings(cls, deadline: float | None = None) -> EmbedPass:
        clock = time.monotonic
        if deadline is None:
            deadline = clock() + settings.EMBED_PASS_SECONDS
        return cls(
            chunks_per_minute=settings.EMBED_CHUNKS_PER_MINUTE,
            daily_budget=settings.EMBED_DAILY_CHUNK_BUDGET,
            deadline=deadline,
            clock=clock,
        )

    async def pace(self, n_chunks: int) -> None:
        now = self.clock()
        if self._next_slot > now:
            await self.sleep(self._next_slot - now)
            now = self._next_slot
        self._next_slot = max(now, self._next_slot) + n_chunks * 60 / (
            self.chunks_per_minute
        )

    def expired(self) -> bool:
        return self.clock() >= self.deadline

    def used_today(self) -> int:
        return (
            EmbeddingUsage.objects.filter(day=pacific_today())
            .values_list("chunks", flat=True)
            .first()
            or 0
        )

    def remaining_today(self) -> int:
        return max(0, self.daily_budget - self.used_today())

    def record(self, n_vectors: int) -> None:
        day = pacific_today()
        EmbeddingUsage.objects.get_or_create(day=day)
        EmbeddingUsage.objects.filter(day=day).update(chunks=F("chunks") + n_vectors)


async def _embed_batch(
    batch: list[Chunk],
    *,
    vector_store: VectorAdapter,
    document_name: str,
    max_retries: int = 4,
    embed_pass: EmbedPass | None = None,
    per_vector: int = 1,
) -> list[str]:
    """Embed one batch, waiting out per-minute limits and stopping on daily ones."""
    for attempt in range(1, max_retries + 1):
        if embed_pass is not None:
            await embed_pass.pace(len(batch))
        try:
            return await vector_store.aadd_documents(batch, per_vector=per_vector)
        except Exception as exc:
            scope = quota_scope(exc)
            if scope == "day":
                raise DailyQuotaError(str(exc)) from exc
            if scope is None:
                raise
            if attempt == max_retries:
                raise
            hinted = retry_delay_seconds(exc)
            if hinted is not None:
                delay = min(hinted + 1, 90)
            elif scope == "minute":
                delay = 60.0
            else:
                delay = float(30 * attempt)
            logger.warning(
                "Rate limited on %s (attempt %d/%d) — waiting %.2fs",
                document_name,
                attempt,
                max_retries,
                delay,
            )
            sleep = embed_pass.sleep if embed_pass is not None else asyncio.sleep
            await sleep(delay)
    return []


async def embed_document(
    document: Document,
    markdown_text: str,
    *,
    adapter: VectorAdapter | None = None,
    max_retries: int = 4,
    embed_pass: EmbedPass | None = None,
    per_vector: int = 1,
) -> int:
    """
    Chunk markdown_text, embed in batches, mark the Document as embedded.
    Returns total chunks written, 0 when no passage holds English.

    ``per_vector`` neighbouring chunks share one vector.

    ``adapter`` defaults to the shared vector provider (issue #92); tests
    inject fakes through this parameter instead of mutating globals or the
    environment.
    """
    # FK access is a sync ORM query — not allowed directly in async context.
    source_slug: str = await sync_to_async(lambda: document.source.slug)()

    metadata = {
        # D6: `source` is the institution slug and `doc_kind` the document
        # type — retrieval filters on these. The CMS filename moves to
        # `source_file` so the keys stay unambiguous.
        "source": source_slug,
        "doc_kind": str(document.doc_kind),
        "source_file": document.filename,
        "source_title": document.title or document.filename,
        "source_url": document.source_url,
    }
    chunks = [
        Chunk(page_content=chunk.text, metadata=metadata | chunk.page_metadata())
        for chunk in split_markdown(markdown_text)
        if has_english(chunk.text)
    ]

    if not chunks:
        logger.warning("[%s] No English passages in the text", document.filename)
        return 0

    vectors = ceil(len(chunks) / per_vector)
    if embed_pass is not None:
        if vectors > embed_pass.daily_budget:
            raise EmbeddingTooLarge(
                f"{document.filename} needs {vectors} vectors, more than the "
                f"daily budget of {embed_pass.daily_budget}"
            )
        remaining = await sync_to_async(embed_pass.remaining_today)()
        if vectors > remaining:
            raise EmbeddingDeferred(
                f"{document.filename} needs {vectors} vectors; "
                f"{remaining} remain in today's budget"
            )

    vector_store = adapter if adapter is not None else await get_vector_store()
    batches = [
        chunks[i : i + CHUNKS_PER_BATCH]
        for i in range(0, len(chunks), CHUNKS_PER_BATCH)
    ]

    stored: list[str] = []
    for idx, batch in enumerate(batches):
        stored += await _embed_batch(
            batch,
            vector_store=vector_store,
            document_name=document.filename,
            max_retries=max_retries,
            embed_pass=embed_pass,
            per_vector=per_vector,
        )
        if embed_pass is not None:
            await sync_to_async(embed_pass.record)(ceil(len(batch) / per_vector))
        logger.info(
            "[%s] batch %d/%d done (%d chunks)",
            document.filename,
            idx + 1,
            len(batches),
            len(batch),
        )

    # The old chunks go last, so the document stays searchable meanwhile. This also
    # removes what a run that stopped halfway left behind.
    await vector_store.adelete_by_source_url(document.source_url, keep=stored)

    document.embedded = True
    document.rough_vectors = vectors < len(chunks)
    await document.asave(update_fields=["embedded", "rough_vectors", "updated_at"])

    return len(chunks)
