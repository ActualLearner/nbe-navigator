"""Embedding pipeline: idempotency, upsert seam, and chunk metadata.

Injection convention (issue #92): fakes are passed straight into
``embed_document(adapter=...)`` — no global adapter state, no factory
patching, no environment mutation.
"""

from asgiref.sync import async_to_sync
from django.test import TestCase

from core.vector_store import DummyVectorAdapter
from documents.services.embedder import embed_document
from documents.tests.factories import create_document


class EmbedderIdempotencyTests(TestCase):
    def setUp(self):
        self.adapter = DummyVectorAdapter()

    def _doc(self):
        return create_document(
            filename="test.pdf",
            title="Test",
            source_url="https://nbe.gov.et/files/test.pdf",
        )

    def test_embed_document_idempotent(self):
        """Embedding the same document twice must not duplicate vectors and
        must leave the document marked embedded — asserted through the
        injected fake's public search interface."""
        doc = self._doc()
        markdown = "# Title\n\nSome content about banking and policy." * 5

        async_to_sync(embed_document)(doc, markdown, adapter=self.adapter)
        doc.refresh_from_db()
        self.assertTrue(doc.embedded)
        first_results = async_to_sync(self.adapter.asearch)("banking")
        self.assertEqual(len(first_results), 1)

        # Re-run embed (idempotent upsert)
        async_to_sync(embed_document)(doc, markdown, adapter=self.adapter)
        doc.refresh_from_db()
        self.assertTrue(doc.embedded)
        second_results = async_to_sync(self.adapter.asearch)("banking")

        # Counts should be identical (upsert, not duplicate)
        self.assertEqual(len(second_results), len(first_results))


class EmbedderUpsertSeamTests(TestCase):
    """embed_document must clear a document's previous chunks before adding
    new ones — on the production adapter this is what turns re-embedding from
    an append into an upsert."""

    def test_embed_document_deletes_previous_chunks_first(self):
        from unittest.mock import AsyncMock

        doc = create_document(
            filename="upsert.pdf",
            title="Upsert",
            source_url="https://nbe.gov.et/files/upsert.pdf",
        )
        adapter = AsyncMock()
        async_to_sync(embed_document)(
            doc, "# Title\n\nBody content." * 10, adapter=adapter
        )

        adapter.adelete_by_source_url.assert_awaited_once_with(
            "https://nbe.gov.et/files/upsert.pdf"
        )
        adapter.aadd_documents.assert_awaited()


class EmbedderMetadataTests(TestCase):
    """D6: chunk metadata carries the institution slug in `source`, the
    document type in `doc_kind`, and the CMS filename moved to `source_file`."""

    def test_chunks_carry_source_slug_and_doc_kind(self):
        from unittest.mock import AsyncMock

        doc = create_document(
            filename="directive.pdf",
            title="A directive",
            source_url="https://nbe.gov.et/files/directive.pdf",
        )
        adapter = AsyncMock()
        async_to_sync(embed_document)(
            doc, "# Title\n\nBody content." * 10, adapter=adapter
        )

        (chunks,), _ = adapter.aadd_documents.call_args
        meta = chunks[0].metadata
        self.assertEqual(meta["source"], "nbe")
        self.assertEqual(meta["doc_kind"], "file")
        self.assertEqual(meta["source_file"], "directive.pdf")
        self.assertEqual(meta["source_url"], doc.source_url)

    def test_html_page_chunks_carry_html_page_kind_and_page_url(self):
        """#70: HTML page chunks embed like any other — D6 metadata keys flow
        from the embedder with doc_kind=html_page and the page URL, which is
        what chat citations use."""
        from unittest.mock import AsyncMock

        doc = create_document(
            filename="our-history",
            title="History of the NBE",
            source_url="https://nbe.gov.et/about-us/our-history/",
            doc_kind="html_page",
        )
        adapter = AsyncMock()
        async_to_sync(embed_document)(
            doc,
            "# History\n\nModern banking in Ethiopia began in 1906." * 5,
            adapter=adapter,
        )

        (chunks,), _ = adapter.aadd_documents.call_args
        meta = chunks[0].metadata
        self.assertEqual(meta["source"], "nbe")
        self.assertEqual(meta["doc_kind"], "html_page")
        self.assertEqual(meta["source_url"], "https://nbe.gov.et/about-us/our-history/")
