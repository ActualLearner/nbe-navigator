from __future__ import annotations

import asyncio
import re as _re

from langchain_core.documents import Document as LCDocument
from langchain_text_splitters import RecursiveCharacterTextSplitter

from core.vector_store import get_vector_store
from documents.models import Document

CHUNKS_PER_BATCH = 20
INTER_BATCH_DELAY = 3.0

_splitter = RecursiveCharacterTextSplitter(
    chunk_size=1000,
    chunk_overlap=100,
    separators=["\n\n", "\n", " ", ""],
)


async def _embed_batch(
    batch: list[LCDocument],
    *,
    document_name: str,
    max_retries: int = 5,
) -> None:
    """Embed one batch with exponential back-off on rate-limit errors."""
    vector_store = await get_vector_store()
    for attempt in range(1, max_retries + 1):
        try:
            await vector_store.aadd_documents(batch)
            return
        except Exception as exc:
            err_str = str(exc)
            if "RESOURCE_EXHAUSTED" in err_str or "429" in err_str:
                if attempt == max_retries:
                    raise
                match = _re.search(r"retryDelay.*?(\d+)s", err_str)
                delay = int(match.group(1)) + 10 if match else 90 + 30 * (attempt - 1)
                print(
                    f"   Rate limited on {document_name} "
                    f"(attempt {attempt}/{max_retries}) — waiting {delay}s …"
                )
                await asyncio.sleep(delay)
            else:
                raise


async def embed_document(
    document: Document, markdown_text: str, *, max_retries: int = 7
) -> int:
    """
    Chunk markdown_text, embed in batches, mark the Document as embedded.
    Returns total chunks written.
    """
    chunks: list[LCDocument] = _splitter.create_documents(
        texts=[markdown_text],
        metadatas=[
            {
                "source": document.filename,
                "source_title": document.title or document.filename,
                "source_url": document.source_url,
            }
        ],
    )

    batches = [
        chunks[i : i + CHUNKS_PER_BATCH]
        for i in range(0, len(chunks), CHUNKS_PER_BATCH)
    ]

    for idx, batch in enumerate(batches):
        await _embed_batch(
            batch, document_name=document.filename, max_retries=max_retries
        )
        print(
            f"   [{document.filename}] batch {idx + 1}/{len(batches)} done ({len(batch)} chunks)"
        )
        if idx < len(batches) - 1:
            await asyncio.sleep(INTER_BATCH_DELAY)

    document.embedded = True
    await document.asave(update_fields=["embedded", "updated_at"])

    return len(chunks)
