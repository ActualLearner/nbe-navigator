from __future__ import annotations

import asyncio
import logging
import re as _re

from asgiref.sync import sync_to_async

from core.document import Chunk
from core.splitter import RecursiveCharacterTextSplitter
from core.vector_store import VectorAdapter, get_vector_store
from documents.models import Document
from documents.services.errors import DailyQuotaError

CHUNKS_PER_BATCH = 20
INTER_BATCH_DELAY = 3.0

_splitter = RecursiveCharacterTextSplitter(
    chunk_size=1000,
    chunk_overlap=100,
    separators=["\n\n", "\n", " ", ""],
)

logger = logging.getLogger(__name__)


async def _embed_batch(
    batch: list[Chunk],
    *,
    vector_store: VectorAdapter,
    document_name: str,
    max_retries: int = 2,
) -> None:
    """Embed one batch with exponential back-off on rate-limit errors."""
    for attempt in range(1, max_retries + 1):
        try:
            await vector_store.aadd_documents(batch)
            return
        except Exception as exc:
            err_str = str(exc)
            # Map explicit daily-quota / quota-exceeded signals to a specific
            # exception so the ETL orchestrator can pause until next day.
            quota_indicators = [
                "DAILY_QUOTA",
                "DAILY QUOTA",
                "quota exceeded",
                "QUOTA_EXCEEDED",
                "RPD",
                "requests per day",
            ]
            if any(k.lower() in err_str.lower() for k in quota_indicators):
                raise DailyQuotaError(err_str) from exc
            if "RESOURCE_EXHAUSTED" in err_str or "429" in err_str:
                if attempt == max_retries:
                    raise
                match = _re.search(r"retryDelay.*?(\d+)s", err_str)
                # Short intra-run waits only — the hourly schedule is the real
                # retry mechanism, so fail fast and let the next run continue.
                delay = int(match.group(1)) + 5 if match else 30 * attempt
                logger.warning(
                    "Rate limited on %s (attempt %d/%d) — waiting %ds",
                    document_name,
                    attempt,
                    max_retries,
                    delay,
                )
                await asyncio.sleep(delay)
            else:
                raise


async def embed_document(
    document: Document,
    markdown_text: str,
    *,
    adapter: VectorAdapter | None = None,
    max_retries: int = 2,
) -> int:
    """
    Chunk markdown_text, embed in batches, mark the Document as embedded.
    Returns total chunks written.

    ``adapter`` defaults to the shared vector provider (issue #92); tests
    inject fakes through this parameter instead of mutating globals or the
    environment.
    """
    vector_store = adapter if adapter is not None else await get_vector_store()
    # Remove any chunks left behind by a previous (possibly partial) run so
    # re-embedding is an upsert, not an append — otherwise a document that
    # failed mid-embed accumulates duplicate chunks on every nightly retry.
    if document.source_url:
        await vector_store.adelete_by_source_url(document.source_url)

    # FK access is a sync ORM query — not allowed directly in async context.
    source_slug: str = await sync_to_async(lambda: document.source.slug)()

    chunks: list[Chunk] = _splitter.create_documents(
        texts=[markdown_text],
        metadatas=[
            {
                # D6: `source` is the institution slug and `doc_kind` the
                # document type — retrieval filters on these. The CMS filename
                # moves to `source_file` so the keys stay unambiguous.
                "source": source_slug,
                "doc_kind": str(document.doc_kind),
                "source_file": document.filename,
                "source_title": document.title or document.filename,
                "source_url": document.source_url,
            }
        ],
    )

    if not chunks:
        logger.warning("[%s] No chunks generated from markdown text", document.filename)
        return 0

    batches = [
        chunks[i : i + CHUNKS_PER_BATCH]
        for i in range(0, len(chunks), CHUNKS_PER_BATCH)
    ]

    for idx, batch in enumerate(batches):
        await _embed_batch(
            batch,
            vector_store=vector_store,
            document_name=document.filename,
            max_retries=max_retries,
        )
        logger.info(
            "[%s] batch %d/%d done (%d chunks)",
            document.filename,
            idx + 1,
            len(batches),
            len(batch),
        )
        if idx < len(batches) - 1:
            await asyncio.sleep(INTER_BATCH_DELAY)

    document.embedded = True
    await document.asave(update_fields=["embedded", "updated_at"])

    return len(chunks)
