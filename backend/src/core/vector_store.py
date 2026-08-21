import os
from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from langchain_core.documents import Document as LCDocument
from langchain_postgres import PGEngine, PGVectorStore
from sqlalchemy import text

from .embeddings import get_embeddings

VECTOR_TABLE = "corpus_chunks"
VECTOR_SIZE = 3072


def metadata_source_filter(slug: str, doc_kind: str | None = None) -> dict:
    """LangChain-postgres filter restricting retrieval to one institution.

    Chunk metadata carries ``source`` (institution slug) and ``doc_kind``
    (D6); this builds the operator-dict filter PGVectorStore applies against
    the JSONB metadata column.
    """
    flt: dict = {"source": {"$eq": slug}}
    if doc_kind is not None:
        flt["doc_kind"] = {"$eq": doc_kind}
    return flt


_pg_engine: PGEngine | None = None


@runtime_checkable
class VectorAdapter(Protocol):
    async def aadd_documents(self, docs: list[LCDocument]): ...

    async def adelete_by_source_url(self, source_url: str) -> None: ...

    async def asearch(
        self,
        query: str,
        *,
        k: int = 5,
        source_urls: Sequence[str] | None = None,
        metadata_filter: dict | None = None,
    ) -> list[LCDocument]: ...


def get_pg_engine() -> PGEngine:
    global _pg_engine
    if _pg_engine is None:
        raw_url = os.environ.get("DATABASE_URL")
        if not raw_url:
            raise RuntimeError(
                "DATABASE_URL environment variable is not set. "
                "Check your .env file or container environment."
            )
        # Accept both spellings — Supabase/Heroku-style URLs sometimes use the
        # short "postgres://" scheme, which the previous replace() missed.
        if raw_url.startswith("postgres://"):
            raw_url = raw_url.replace("postgres://", "postgresql://", 1)
        async_url = raw_url.replace("postgresql://", "postgresql+psycopg_async://", 1)
        _pg_engine = PGEngine.from_connection_string(url=async_url)
    return _pg_engine


class ProductionVectorAdapter:
    """Adapter that wraps a real `PGVectorStore` instance.

    Provides a small seam so callers can program against a stable Interface
    while the Implementation delegates to the concrete LangChain store.
    """

    def __init__(self, store: PGVectorStore):
        self._store = store

    async def aadd_documents(self, docs: list[LCDocument]):
        return await self._store.aadd_documents(docs)

    async def adelete_by_source_url(self, source_url: str) -> None:
        """Delete every chunk previously embedded for a document.

        Called before re-embedding so partial failures / re-runs upsert
        instead of appending duplicates. ``source_url`` lives inside the
        ``langchain_metadata`` JSON column (the table has no dedicated
        metadata columns), so PGVectorStore's filter-based delete cannot
        target it — a direct SQL delete is the reliable path.
        """
        engine = get_pg_engine()
        async with engine._pool.connect() as conn:
            await conn.execute(
                text(
                    f'DELETE FROM "{VECTOR_TABLE}" '  # nosec — constant table name
                    "WHERE langchain_metadata->>'source_url' = :source_url"
                ),
                {"source_url": source_url},
            )
            await conn.commit()

    async def asearch(
        self,
        query: str,
        *,
        k: int = 5,
        source_urls: Sequence[str] | None = None,
        metadata_filter: dict | None = None,
    ) -> list[LCDocument]:
        """Scoped similarity search.

        The scope narrows the search *inside* the store — pinned documents
        via their ``source_url``s and/or a metadata filter built with
        ``metadata_source_filter``. A scope that matches nothing returns an
        empty result (fail closed); there is no fallback to unfiltered search.
        Pass ``source_urls=None`` (not ``[]``) for unscoped retrieval.
        """
        flt: dict | None = None
        if source_urls:
            flt = {"source_url": {"$in": list(source_urls)}}
        if metadata_filter:
            flt = {**(flt or {}), **metadata_filter}
        return await self._store.asimilarity_search(query, k=k, filter=flt)


class DummyVectorAdapter:
    """In-memory adapter for tests.

    Stores documents grouped by `source` metadata key and supports
    idempotent upserts by replacing previous entries for a source.
    """

    def __init__(self):
        # source_url -> list of documents
        self._store: dict[str, list[dict]] = {}

    async def aadd_documents(self, docs: list[LCDocument]):
        if not docs:
            return
        # Expect metadata['source'] to be present on each doc
        source = (
            docs[0].metadata.get("source") if hasattr(docs[0], "metadata") else None
        )
        if not source:
            # fallback: use generic key
            source = "unknown"
        # replace existing documents for this source (idempotent upsert)
        self._store[source] = [
            {
                "text": getattr(d, "page_content", None) or getattr(d, "content", None),
                "metadata": getattr(d, "metadata", {}),
            }
            for d in docs
        ]

    async def adelete_by_source_url(self, source_url: str) -> None:
        for key, docs in list(self._store.items()):
            if any(d["metadata"].get("source_url") == source_url for d in docs):
                del self._store[key]

    async def asearch(
        self,
        query: str,
        *,
        k: int = 5,
        source_urls: Sequence[str] | None = None,
        metadata_filter: dict | None = None,
    ) -> list[LCDocument]:
        """Same scoped-search contract as the production adapter.

        Substring match on the query; scope filters apply inside the search
        and fail closed — a scope matching nothing yields an empty result.
        """
        allowed_urls = set(source_urls) if source_urls else None
        out: list[dict] = []
        for docs in self._store.values():
            for d in docs:
                if query.lower() not in (d["text"] or "").lower():
                    continue
                meta = d["metadata"]
                if allowed_urls is not None and meta.get("source_url") not in (
                    allowed_urls
                ):
                    continue
                if metadata_filter and not _metadata_matches(meta, metadata_filter):
                    continue
                out.append(d)
        return out[:k]


def _metadata_matches(metadata: dict, filter_dict: dict) -> bool:
    """Evaluate the langchain-postgres operator-dict filters the dummy store
    supports (``$eq`` and plain equality)."""
    for key, condition in filter_dict.items():
        expected = (
            condition.get("$eq")
            if isinstance(condition, dict) and "$eq" in condition
            else condition
        )
        if metadata.get(key) != expected:
            return False
    return True


async def get_vector_store() -> VectorAdapter:
    """Factory returning the injected test adapter or the production adapter.

    Tests inject fakes via ``set_vector_adapter`` / ``reset_vector_adapter``
    instead of mutating process-wide environment variables. The production
    ``PGVectorStore`` is cached — it is built once, not per embed batch.
    """
    global _production_adapter
    if _adapter_override is not None:
        return _adapter_override
    if _production_adapter is None:
        store = await PGVectorStore.create(
            engine=get_pg_engine(),
            embedding_service=get_embeddings(),
            table_name=VECTOR_TABLE,
        )
        _production_adapter = ProductionVectorAdapter(store)
    return _production_adapter


_adapter_override: VectorAdapter | None = None
_production_adapter: ProductionVectorAdapter | None = None


def set_vector_adapter(adapter: VectorAdapter) -> None:
    """Inject an adapter for tests; takes precedence over the factory."""
    global _adapter_override
    _adapter_override = adapter


def reset_vector_adapter() -> None:
    """Drop any injected adapter and the cached production adapter."""
    global _adapter_override, _production_adapter
    _adapter_override = None
    _production_adapter = None


# ── Table initialisation ──────────────────────────────────────────────────────


async def init_vector_table() -> None:
    engine = get_pg_engine()
    async with engine._pool.connect() as conn:
        result = await conn.execute(
            text(
                """
                SELECT 1
                FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = :table_name
                """
            ),
            {"table_name": VECTOR_TABLE},
        )
        if result.scalar_one_or_none() is not None:
            return
    engine.init_vectorstore_table(
        VECTOR_TABLE, vector_size=VECTOR_SIZE, overwrite_existing=False
    )
