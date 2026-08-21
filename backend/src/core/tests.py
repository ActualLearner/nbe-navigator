"""Tests for the vector-store adapters (previously untested)."""

from asgiref.sync import async_to_sync
from core.vector_store import DummyVectorAdapter, ProductionVectorAdapter, VectorAdapter
from django.test import TestCase
from langchain_core.documents import Document as LCDocument


def _doc(text: str, source: str, source_url: str) -> LCDocument:
    return LCDocument(
        page_content=text,
        metadata={"source": source, "source_url": source_url},
    )


class DummyVectorAdapterTests(TestCase):
    def test_add_documents_is_idempotent_per_source(self):
        adapter = DummyVectorAdapter()
        async_to_sync(adapter.aadd_documents)(
            [_doc("v1 chunk", "a.pdf", "https://x/a.pdf")]
        )
        async_to_sync(adapter.aadd_documents)(
            [_doc("v2 chunk", "a.pdf", "https://x/a.pdf")]
        )

        retriever = adapter.as_retriever()
        self.assertEqual(len(retriever.get_relevant_documents("chunk")), 1)
        self.assertEqual(
            retriever.get_relevant_documents("chunk")[0]["text"], "v2 chunk"
        )

    def test_delete_by_source_url_removes_only_that_document(self):
        adapter = DummyVectorAdapter()
        async_to_sync(adapter.aadd_documents)(
            [_doc("keep me", "a.pdf", "https://x/a.pdf")]
        )
        async_to_sync(adapter.aadd_documents)(
            [_doc("drop me", "b.pdf", "https://x/b.pdf")]
        )

        async_to_sync(adapter.adelete_by_source_url)("https://x/b.pdf")

        retriever = adapter.as_retriever()
        self.assertEqual(len(retriever.get_relevant_documents("keep")), 1)
        self.assertEqual(retriever.get_relevant_documents("drop"), [])

    def test_empty_add_is_a_no_op(self):
        adapter = DummyVectorAdapter()
        async_to_sync(adapter.aadd_documents)([])
        self.assertEqual(adapter.as_retriever().get_relevant_documents("x"), [])


class VectorAdapterProtocolTests(TestCase):
    def test_both_adapters_satisfy_the_protocol(self):
        # ProductionVectorAdapter is checked structurally — instantiating it
        # would need a live PGVectorStore.
        self.assertTrue(issubclass(DummyVectorAdapter, VectorAdapter))
        for name in ("aadd_documents", "adelete_by_source_url", "as_retriever"):
            self.assertTrue(
                hasattr(ProductionVectorAdapter, name),
                f"ProductionVectorAdapter must implement {name}",
            )


class MetadataSourceFilterTests(TestCase):
    """D6: retrieval can be scoped to one institution's chunks."""

    def test_filter_by_source_slug(self):
        from core.vector_store import metadata_source_filter

        self.assertEqual(metadata_source_filter("nbe"), {"source": {"$eq": "nbe"}})

    def test_filter_by_source_and_doc_kind(self):
        from core.vector_store import metadata_source_filter

        self.assertEqual(
            metadata_source_filter("nbe", "html_page"),
            {"source": {"$eq": "nbe"}, "doc_kind": {"$eq": "html_page"}},
        )
