"""Tests for the vector-store adapters (previously untested)."""

from asgiref.sync import async_to_sync
from core.vector_store import (
    DummyVectorAdapter,
    ProductionVectorAdapter,
    VectorAdapter,
    metadata_source_filter,
)
from django.test import TestCase
from langchain_core.documents import Document as LCDocument


def _doc(text: str, source: str, source_url: str) -> LCDocument:
    return LCDocument(
        page_content=text,
        metadata={"source": source, "source_url": source_url},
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
        adapter = ProductionVectorAdapter(store)  # type: ignore[arg-type]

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
        adapter = ProductionVectorAdapter(store)  # type: ignore[arg-type]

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
        adapter = ProductionVectorAdapter(store)  # type: ignore[arg-type]

        async_to_sync(adapter.asearch)("query")

        self.assertIsNone(store.calls[0]["filter"])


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
