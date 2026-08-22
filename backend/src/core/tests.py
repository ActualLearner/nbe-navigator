"""Tests for the vector-store adapters and provider container.

Injection convention (issue #92): fakes are constructed and passed at the
seam; adapter-kind selection tests use ``override_settings`` +
``reset_vector_provider()``. No test writes to ``os.environ``.
"""

from asgiref.sync import async_to_sync
from core.vector_store import (
    DummyVectorAdapter,
    PgEngineWrapper,
    ProductionVectorAdapter,
    VectorAdapter,
    get_vector_provider,
    metadata_source_filter,
    reset_vector_provider,
)
from django.core.exceptions import ImproperlyConfigured
from django.test import TestCase, override_settings
from langchain_core.documents import Document as LCDocument


def _doc(text: str, source: str, source_url: str) -> LCDocument:
    return LCDocument(
        page_content=text,
        metadata={"source": source, "source_url": source_url},
    )


class RecordingConnection:
    """Spy connection: records (sql, params) pairs at the public boundary."""

    def __init__(self, existing_table: bool = True):
        self.calls: list[tuple[str, dict]] = []
        self.existing_table = existing_table
        self.committed = False

    async def execute(self, sql, params=None):
        self.calls.append((str(sql), params or {}))
        return _QueryResult(self.existing_table)

    async def commit(self):
        self.committed = True


class _QueryResult:
    def __init__(self, exists: bool):
        self._exists = exists

    def scalar_one_or_none(self):
        return 1 if self._exists else None


class RecordingPool:
    def __init__(self, conn: RecordingConnection):
        self.conn = conn

    def connect(self):
        return _ConnectContext(self.conn)


class _ConnectContext:
    def __init__(self, conn):
        self.conn = conn

    async def __aenter__(self):
        return self.conn

    async def __aexit__(self, *exc):
        return False


class FakeEngine:
    """Fake PGEngine exposing only the surface PgEngineWrapper may use."""

    def __init__(self, conn: RecordingConnection):
        self._pool = RecordingPool(conn)
        self.init_calls: list[dict] = []

    def init_vectorstore_table(self, table_name, *, vector_size, overwrite_existing):
        self.init_calls.append(
            {
                "table_name": table_name,
                "vector_size": vector_size,
                "overwrite_existing": overwrite_existing,
            }
        )


class RecordingStore:
    """Fake PGVectorStore that records asimilarity_search kwargs."""

    def __init__(self, results: list[LCDocument] | None = None):
        self.results = results or []
        self.calls: list[dict] = []

    async def asimilarity_search(self, query, k=4, filter=None):
        self.calls.append({"query": query, "k": k, "filter": filter})
        return self.results


class DummyVectorAdapterTests(TestCase):
    def setUp(self):
        self.adapter = DummyVectorAdapter()

    def _seed(self):
        async_to_sync(self.adapter.aadd_documents)(
            [_doc("v1 chunk", "a.pdf", "https://x/a.pdf")]
        )

    def test_add_documents_is_idempotent_per_source(self):
        self._seed()
        async_to_sync(self.adapter.aadd_documents)(
            [_doc("v2 chunk", "a.pdf", "https://x/a.pdf")]
        )

        results = async_to_sync(self.adapter.asearch)("chunk")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["text"], "v2 chunk")

    def test_delete_by_source_url_removes_only_that_document(self):
        async_to_sync(self.adapter.aadd_documents)(
            [_doc("keep me", "a.pdf", "https://x/a.pdf")]
        )
        async_to_sync(self.adapter.aadd_documents)(
            [_doc("drop me", "b.pdf", "https://x/b.pdf")]
        )

        async_to_sync(self.adapter.adelete_by_source_url)("https://x/b.pdf")

        self.assertEqual(len(async_to_sync(self.adapter.asearch)("keep")), 1)
        self.assertEqual(async_to_sync(self.adapter.asearch)("drop"), [])

    def test_empty_add_is_a_no_op(self):
        async_to_sync(self.adapter.aadd_documents)([])
        self.assertEqual(async_to_sync(self.adapter.asearch)("x"), [])


class ScopedSearchTests(TestCase):
    """The scoped-search seam: scope applies inside the search and fails
    closed — a scope matching nothing stays empty."""

    def setUp(self):
        self.dummy = DummyVectorAdapter()
        async_to_sync(self.dummy.aadd_documents)(
            [
                _doc("pinned chunk", "nbe", "https://x/pinned.pdf"),
                _doc("other chunk", "nbe", "https://x/other.pdf"),
            ]
        )

    def test_dummy_scope_returns_only_pinned_urls(self):
        results = async_to_sync(self.dummy.asearch)(
            "chunk", source_urls=["https://x/pinned.pdf"]
        )
        urls = [d["metadata"]["source_url"] for d in results]
        self.assertEqual(urls, ["https://x/pinned.pdf"])

    def test_dummy_scope_matching_nothing_is_empty(self):
        results = async_to_sync(self.dummy.asearch)(
            "chunk", source_urls=["https://x/missing.pdf"]
        )
        self.assertEqual(results, [])

    def test_dummy_metadata_filter_via_source_slug(self):
        results = async_to_sync(self.dummy.asearch)(
            "chunk", metadata_filter=metadata_source_filter("nbe")
        )
        self.assertEqual(len(results), 2)

    def test_dummy_metadata_filter_excludes_other_sources(self):
        results = async_to_sync(self.dummy.asearch)(
            "chunk", metadata_filter=metadata_source_filter("esx")
        )
        self.assertEqual(results, [])

    def test_production_builds_in_filter_for_scoped_search(self):
        store = RecordingStore(results=[_doc("hit", "p.pdf", "https://x/p.pdf")])
        ops = PgEngineWrapper(FakeEngine(RecordingConnection()))
        adapter = ProductionVectorAdapter(store, ops)  # type: ignore[arg-type]

        results = async_to_sync(adapter.asearch)(
            "query",
            k=3,
            source_urls=["https://x/a.pdf", "https://x/b.pdf"],
        )

        self.assertEqual(results, store.results)
        self.assertEqual(
            store.calls,
            [
                {
                    "query": "query",
                    "k": 3,
                    "filter": {
                        "source_url": {"$in": ["https://x/a.pdf", "https://x/b.pdf"]}
                    },
                }
            ],
        )

    def test_production_merges_metadata_filter_with_url_scope(self):
        store = RecordingStore()
        ops = PgEngineWrapper(FakeEngine(RecordingConnection()))
        adapter = ProductionVectorAdapter(store, ops)  # type: ignore[arg-type]

        async_to_sync(adapter.asearch)(
            "query",
            source_urls=["https://x/a.pdf"],
            metadata_filter=metadata_source_filter("nbe"),
        )

        self.assertEqual(
            store.calls[0]["filter"],
            {
                "source_url": {"$in": ["https://x/a.pdf"]},
                "source": {"$eq": "nbe"},
            },
        )

    def test_production_unscoped_search_passes_no_filter(self):
        store = RecordingStore()
        ops = PgEngineWrapper(FakeEngine(RecordingConnection()))
        adapter = ProductionVectorAdapter(store, ops)  # type: ignore[arg-type]

        async_to_sync(adapter.asearch)("query")

        self.assertIsNone(store.calls[0]["filter"])


class ProviderSelectionTests(TestCase):
    """Adapter kind binds once from Django settings (issue #92).

    Selection tests use ``override_settings`` + ``reset_vector_provider()`` —
    zero environment mutation, no factory patching.
    """

    def setUp(self):
        reset_vector_provider()
        self.addCleanup(reset_vector_provider)

    def test_default_kind_is_production(self):
        self.assertEqual(get_vector_provider().kind, "production")

    def test_dummy_kind_serves_in_memory_adapter(self):
        with override_settings(VECTOR_ADAPTER="dummy"):
            reset_vector_provider()
            adapter = async_to_sync(get_vector_provider().adapter)()

        self.assertIsInstance(adapter, DummyVectorAdapter)

    def test_unknown_kind_fails_closed(self):
        with override_settings(VECTOR_ADAPTER="nonsense"):
            reset_vector_provider()
            with self.assertRaises(ImproperlyConfigured):
                async_to_sync(get_vector_provider().adapter)()

    def test_adapter_is_cached_per_provider(self):
        with override_settings(VECTOR_ADAPTER="dummy"):
            provider = get_vector_provider()
            first = async_to_sync(provider.adapter)()
            second = async_to_sync(provider.adapter)()

        self.assertIs(first, second)

    def test_reset_builds_new_provider_from_current_settings(self):
        before = get_vector_provider()
        with override_settings(VECTOR_ADAPTER="dummy"):
            reset_vector_provider()
            after = get_vector_provider()

        self.assertIsNot(before, after)
        self.assertEqual(after.kind, "dummy")

    def test_dummy_kind_needs_no_database(self):
        with override_settings(VECTOR_ADAPTER="dummy"):
            reset_vector_provider()
            provider = get_vector_provider()
            async_to_sync(provider.adapter)()

        self.assertIsNone(provider._engine)


class PublicTableOpsTests(TestCase):
    """Deletion and table init are explicit public methods on the engine
    wrapper; SQL is observed through a spy connection at the public boundary,
    never via pool internals."""

    def test_wrapper_deletes_only_matching_source_url(self):
        conn = RecordingConnection()
        ops = PgEngineWrapper(FakeEngine(conn))

        async_to_sync(ops.delete_chunks_by_source_url)("https://x/a.pdf")

        sql, params = conn.calls[0]
        self.assertIn("DELETE FROM", sql.upper())
        self.assertIn("corpus_chunks", sql)
        self.assertEqual(params, {"source_url": "https://x/a.pdf"})
        self.assertTrue(conn.committed)

    def test_production_delete_delegates_to_public_wrapper_method(self):
        class RecordingTableOps:
            def __init__(self):
                self.deleted: list[str] = []

            async def delete_chunks_by_source_url(self, source_url: str) -> None:
                self.deleted.append(source_url)

        table_ops = RecordingTableOps()
        adapter = ProductionVectorAdapter(RecordingStore(), table_ops)  # type: ignore[arg-type]  # noqa: E501

        async_to_sync(adapter.adelete_by_source_url)("https://x/a.pdf")

        self.assertEqual(table_ops.deleted, ["https://x/a.pdf"])

    def test_ensure_table_skips_existing_table(self):
        conn = RecordingConnection(existing_table=True)
        engine = FakeEngine(conn)
        ops = PgEngineWrapper(engine)

        await_ensure = async_to_sync(ops.ensure_table)
        await_ensure()

        self.assertEqual(len(conn.calls), 1)
        self.assertEqual(engine.init_calls, [])

    def test_ensure_table_creates_missing_table(self):
        conn = RecordingConnection(existing_table=False)
        engine = FakeEngine(conn)
        ops = PgEngineWrapper(engine)

        async_to_sync(ops.ensure_table)()

        check_sql, check_params = conn.calls[0]
        self.assertIn("information_schema.tables", check_sql)
        self.assertEqual(check_params, {"table_name": "corpus_chunks"})
        self.assertEqual(
            engine.init_calls,
            [
                {
                    "table_name": "corpus_chunks",
                    "vector_size": 3072,
                    "overwrite_existing": False,
                }
            ],
        )


class VectorAdapterProtocolTests(TestCase):
    def test_both_adapters_satisfy_the_protocol(self):
        # ProductionVectorAdapter is checked structurally — instantiating it
        # would need a live PGVectorStore.
        self.assertTrue(issubclass(DummyVectorAdapter, VectorAdapter))
        self.assertTrue(issubclass(ProductionVectorAdapter, VectorAdapter))
        for name in ("aadd_documents", "adelete_by_source_url", "asearch"):
            self.assertTrue(
                hasattr(DummyVectorAdapter, name)
                and hasattr(ProductionVectorAdapter, name),
                f"both adapters must implement {name}",
            )


class MetadataSourceFilterTests(TestCase):
    """D6: retrieval can be scoped to one institution's chunks."""

    def test_filter_by_source_slug(self):
        self.assertEqual(metadata_source_filter("nbe"), {"source": {"$eq": "nbe"}})

    def test_filter_by_source_and_doc_kind(self):
        self.assertEqual(
            metadata_source_filter("nbe", "html_page"),
            {"source": {"$eq": "nbe"}, "doc_kind": {"$eq": "html_page"}},
        )


class WorkerConfigTests(TestCase):
    """The gunicorn worker must not send lifespan protocol messages — Django's
    ASGI handler rejects them, which was pure boot-time noise in Sentry."""

    def test_worker_disables_lifespan(self):
        from config.uvicorn_worker import LifespanOffWorker

        self.assertEqual(LifespanOffWorker.CONFIG_KWARGS.get("lifespan"), "off")
