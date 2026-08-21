"""Vector store provider — single owner of adapter selection, creation,
and caching (issue #92).

Binding: the active adapter *kind* comes from Django settings
(``VECTOR_ADAPTER``: ``"production"`` or ``"dummy"``), which read the
environment once at startup — never at call time. ``get_vector_provider()``
lazily builds one process-wide :class:`VectorProvider` owning the cached
engine + store pair; both the embed path and the chat path consume it, so
calling for the adapter is cheap everywhere.

Test convention for this module's consumers:

- Constructor injection where the seam exists (``embed_document(adapter=...)``,
  ``RagChatBot(vector_store=...)``) — fakes are constructed and passed in.
- Provider-selection tests use ``override_settings(VECTOR_ADAPTER=...)``
  together with ``reset_vector_provider()`` so the next build re-reads
  settings. Zero ``os.environ`` writes anywhere in the suite.
"""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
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


def _async_database_url() -> str:
    """Build the psycopg-async connection URL from Django settings."""
    raw_url = getattr(settings, "DATABASE_URL", "")
    if not raw_url:
        raise RuntimeError(
            "DATABASE_URL is not set. Check your .env file or environment."
        )
    # Accept both spellings — Supabase/Heroku-style URLs sometimes use the
    # short "postgres://" scheme.
    if raw_url.startswith("postgres://"):
        raw_url = raw_url.replace("postgres://", "postgresql://", 1)
    return raw_url.replace("postgresql://", "postgresql+psycopg_async://", 1)


class PgEngineWrapper:
    """Owns every private-pool access to the LangChain ``PGEngine``.

    Chunk deletion and table initialisation are explicit public methods on
    this wrapper; nothing outside it touches ``engine._pool``, so LangChain
    upgrades cannot silently break our SQL paths.
    """

    def __init__(self, engine: PGEngine):
        self._engine = engine

    async def delete_chunks_by_source_url(self, source_url: str) -> None:
        """Delete every chunk previously embedded for a document.

        Called before re-embedding so partial failures / re-runs upsert
        instead of appending duplicates. ``source_url`` lives inside the
        ``langchain_metadata`` JSON column (the table has no dedicated
        metadata columns), so PGVectorStore's filter-based delete cannot
        target it — a direct SQL delete is the reliable path.
        """
        async with self._engine._pool.connect() as conn:
            await conn.execute(
                text(
                    f'DELETE FROM "{VECTOR_TABLE}" '  # nosec — constant table name
                    "WHERE langchain_metadata->>'source_url' = :source_url"
                ),
                {"source_url": source_url},
            )
            await conn.commit()

    async def ensure_table(self) -> None:
        """Create the vector table if it does not already exist."""
        engine = self._engine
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


class ProductionVectorAdapter:
    """Adapter that wraps a real `PGVectorStore` instance.

    Provides a small seam so callers can program against a stable Interface
    while the Implementation delegates to the concrete LangChain store.
    Deletion goes through the public methods of the owned
    :class:`PgEngineWrapper`, never through pool internals directly.
    """

    def __init__(self, store: PGVectorStore, table_ops: PgEngineWrapper):
        self._store = store
        self._table_ops = table_ops

    async def aadd_documents(self, docs: list[LCDocument]):
        return await self._store.aadd_documents(docs)

    async def adelete_by_source_url(self, source_url: str) -> None:
        """Delete every chunk previously embedded for a document."""
        await self._table_ops.delete_chunks_by_source_url(source_url)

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


class VectorProvider:
    """Lazy container owning the cached engine + store pair.

    The adapter kind is bound from Django settings when the provider is
    created (once per process in production); the engine, table operations,
    and adapter are built lazily on first use and reused thereafter.
    """

    def __init__(self, kind: str | None = None):
        self.kind = kind or getattr(settings, "VECTOR_ADAPTER", "production")
        self._engine: PGEngine | None = None
        self._table_ops: PgEngineWrapper | None = None
        self._adapter: VectorAdapter | None = None

    @classmethod
    def from_settings(cls) -> "VectorProvider":
        return cls()

    def engine(self) -> PGEngine:
        if self._engine is None:
            self._engine = PGEngine.from_connection_string(url=_async_database_url())
        return self._engine

    def table_ops(self) -> PgEngineWrapper:
        if self._table_ops is None:
            self._table_ops = PgEngineWrapper(self.engine())
        return self._table_ops

    async def adapter(self) -> VectorAdapter:
        if self._adapter is not None:
            return self._adapter
        if self.kind == "dummy":
            self._adapter = DummyVectorAdapter()
        elif self.kind == "production":
            store = await PGVectorStore.create(
                engine=self.engine(),
                embedding_service=get_embeddings(),
                table_name=VECTOR_TABLE,
            )
            self._adapter = ProductionVectorAdapter(store, self.table_ops())
        else:
            raise ImproperlyConfigured(
                f"Unknown VECTOR_ADAPTER kind {self.kind!r} "
                '(expected "production" or "dummy").'
            )
        return self._adapter

    async def ensure_table(self) -> None:
        """Create the vector table behind the engine wrapper's public method."""
        await self.table_ops().ensure_table()


_provider: VectorProvider | None = None


def get_vector_provider() -> VectorProvider:
    """Return the process-wide provider, building it lazily on first use."""
    global _provider
    if _provider is None:
        _provider = VectorProvider.from_settings()
    return _provider


def reset_vector_provider() -> None:
    """Drop the cached provider (tests call this around override_settings)."""
    global _provider
    _provider = None


async def get_vector_store() -> VectorAdapter:
    """The shared provider's adapter — cheap to call repeatedly."""
    return await get_vector_provider().adapter()
