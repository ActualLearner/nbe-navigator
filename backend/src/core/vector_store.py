"""Vector store provider — single owner of adapter selection, creation,
and caching (issue #92, #186).

Binding: the active adapter *kind* comes from Django settings
(``VECTOR_ADAPTER``: ``"production"`` or ``"dummy"``), which read the
environment once at startup — never at call time. ``get_vector_provider()``
lazily builds one process-wide :class:`VectorProvider` owning the cached
engine + store pair; both the embed path and the chat path consume it, so
calling for the adapter is cheap everywhere.
"""

from collections.abc import Callable, Sequence
from typing import Protocol, runtime_checkable
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .document import Chunk
from .embeddings import EMBEDDING_DIMENSIONS, get_embeddings
from .pgvector_store import PgVectorStore, PruneResult

VECTOR_TABLE = "corpus_chunks"
VECTOR_SIZE = EMBEDDING_DIMENSIONS


def metadata_source_filter(slug: str, doc_kind: str | None = None) -> dict:
    """Filter restricting retrieval to one institution.

    Chunk metadata carries ``source`` (institution slug) and ``doc_kind``
    (D6); this builds the operator-dict filter applied against metadata.
    """
    flt: dict = {"source": {"$eq": slug}}
    if doc_kind is not None:
        flt["doc_kind"] = {"$eq": doc_kind}
    return flt


@runtime_checkable
class VectorAdapter(Protocol):
    async def aadd_documents(
        self, docs: list[Chunk], *, per_vector: int = 1
    ) -> list[str]: ...

    async def adelete_by_source_url(
        self, source_url: str, *, keep: Sequence[str] = ()
    ) -> None: ...

    async def amove_source_url(self, old_url: str, new_url: str) -> None: ...

    async def asearch(
        self,
        query: str,
        *,
        k: int = 5,
        source_urls: Sequence[str] | None = None,
        metadata_filter: dict | None = None,
    ) -> list[Chunk]: ...


def _async_database_url() -> str:
    """Build the database connection URL from Django settings."""
    raw_url = getattr(settings, "DATABASE_URL", "")
    if not raw_url:
        raise RuntimeError(
            "DATABASE_URL is not set. Check your .env file or environment."
        )
    if raw_url.startswith("postgres://"):
        raw_url = raw_url.replace("postgres://", "postgresql://", 1)
    return raw_url


class ProductionVectorAdapter:
    """Adapter that wraps our in-house `PgVectorStore` instance."""

    def __init__(self, store: PgVectorStore):
        self._store = store

    async def aadd_documents(
        self, docs: list[Chunk], *, per_vector: int = 1
    ) -> list[str]:
        """Store chunks and return their ids; ``per_vector`` neighbours share one."""
        return await self._store.aadd_documents(docs, per_vector=per_vector)

    async def adelete_by_source_url(
        self, source_url: str, *, keep: Sequence[str] = ()
    ) -> None:
        """Delete a document's chunks, except the ids in ``keep``."""
        await self._store.adelete_by_source_url(source_url, keep=keep)

    async def aprune(self, keep: Callable[[str], bool], *, delete: bool) -> PruneResult:
        """Find the passages whose text ``keep`` refuses, and delete them if asked."""
        return await self._store.aprune(keep, delete=delete)

    async def amove_source_url(self, old_url: str, new_url: str) -> None:
        """Give the chunks of one address to another."""
        await self._store.amove_source_url(old_url, new_url)

    async def asearch(
        self,
        query: str,
        *,
        k: int = 5,
        source_urls: Sequence[str] | None = None,
        metadata_filter: dict | None = None,
    ) -> list[Chunk]:
        """Scoped similarity search."""
        if source_urls is not None and not source_urls:
            return []
        flt: dict | None = None
        if source_urls is not None:
            flt = {"source_url": {"$in": list(source_urls)}}
        if metadata_filter:
            flt = {**(flt or {}), **metadata_filter}
        return await self._store.asimilarity_search(query, k=k, filter=flt)


class DummyVectorAdapter:
    """In-memory adapter for tests, with the production adapter's contract."""

    def __init__(self):
        self._chunks: dict[str, Chunk] = {}

    async def aadd_documents(
        self, docs: list[Chunk], *, per_vector: int = 1
    ) -> list[str]:
        ids = [str(uuid4()) for _ in docs]
        self._chunks.update(zip(ids, docs, strict=True))
        return ids

    async def adelete_by_source_url(
        self, source_url: str, *, keep: Sequence[str] = ()
    ) -> None:
        self._chunks = {
            chunk_id: chunk
            for chunk_id, chunk in self._chunks.items()
            if chunk_id in keep or chunk.metadata.get("source_url") != source_url
        }

    async def amove_source_url(self, old_url: str, new_url: str) -> None:
        for chunk in self._chunks.values():
            if chunk.metadata.get("source_url") == old_url:
                chunk.metadata = chunk.metadata | {"source_url": new_url}

    async def asearch(
        self,
        query: str,
        *,
        k: int = 5,
        source_urls: Sequence[str] | None = None,
        metadata_filter: dict | None = None,
    ) -> list[Chunk]:
        """Same scoped-search contract as the production adapter.

        Substring match on the query; scope filters apply inside the search
        and fail closed — a scope matching nothing yields an empty result.
        """
        if source_urls is not None and not source_urls:
            return []
        allowed_urls = set(source_urls) if source_urls is not None else None
        out: list[Chunk] = []
        for chunk in self._chunks.values():
            if query.lower() not in chunk.page_content.lower():
                continue
            meta = chunk.metadata
            if allowed_urls is not None and meta.get("source_url") not in allowed_urls:
                continue
            if metadata_filter and not _metadata_matches(meta, metadata_filter):
                continue
            out.append(chunk)
        return out[:k]


def _metadata_matches(metadata: dict, filter_dict: dict) -> bool:
    """Evaluate equality and inclusion filters supported by the dummy store."""
    for key, condition in filter_dict.items():
        if isinstance(condition, dict) and "$in" in condition:
            if metadata.get(key) not in condition["$in"]:
                return False
            continue
        expected = (
            condition.get("$eq")
            if isinstance(condition, dict) and "$eq" in condition
            else condition
        )
        if metadata.get(key) != expected:
            return False
    return True


class VectorProvider:
    """Lazy container owning the vector adapter.

    The adapter kind is bound from Django settings when the provider is
    created; adapter is built lazily on first use.
    """

    def __init__(self, kind: str | None = None):
        self.kind = kind or getattr(settings, "VECTOR_ADAPTER", "production")
        self._adapter: VectorAdapter | None = None

    @classmethod
    def from_settings(cls) -> "VectorProvider":
        return cls()

    async def adapter(self) -> VectorAdapter:
        if self._adapter is not None:
            return self._adapter
        if self.kind == "dummy":
            self._adapter = DummyVectorAdapter()
        elif self.kind == "production":
            store = PgVectorStore(
                connection_url=_async_database_url(),
                table_name=VECTOR_TABLE,
                embedding_service=get_embeddings(),
                vector_size=VECTOR_SIZE,
            )
            self._adapter = ProductionVectorAdapter(store)
        else:
            raise ImproperlyConfigured(
                f"Unknown VECTOR_ADAPTER kind {self.kind!r} "
                '(expected "production" or "dummy").'
            )
        return self._adapter

    async def ensure_table(self) -> None:
        """Create the vector table if running with production adapter."""
        if self.kind == "production":
            store = PgVectorStore(
                connection_url=_async_database_url(),
                table_name=VECTOR_TABLE,
                embedding_service=get_embeddings(),
                vector_size=VECTOR_SIZE,
            )
            await store.ensure_table()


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
