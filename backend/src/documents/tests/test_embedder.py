"""Embedding pipeline: idempotency, upsert seam, and chunk metadata.

Injection convention (issue #92): fakes are passed straight into
``embed_document(adapter=...)`` — no global adapter state, no factory
patching, no environment mutation.
"""

from unittest.mock import ANY, AsyncMock, call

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


class EmbedderReplaceTests(TestCase):
    def test_old_chunks_are_deleted_after_the_new_ones_are_stored(self):
        """The document stays searchable while it is embedded again."""
        doc = create_document(
            filename="again.pdf", source_url="https://nbe.gov.et/files/again.pdf"
        )
        adapter = AsyncMock()
        adapter.aadd_documents.return_value = ["new-id"]

        async_to_sync(embed_document)(doc, "Body content. " * 10, adapter=adapter)

        self.assertEqual(
            adapter.mock_calls,
            [
                call.aadd_documents(ANY, per_vector=1),
                call.adelete_by_source_url(doc.source_url, keep=["new-id"]),
            ],
        )

    def test_a_failed_run_leaves_the_old_chunks(self):
        doc = create_document(filename="fails.pdf", source_url="https://x/fails.pdf")
        adapter = AsyncMock()
        adapter.aadd_documents.side_effect = RuntimeError("provider down")

        with self.assertRaises(RuntimeError):
            async_to_sync(embed_document)(doc, "Body content.", adapter=adapter)

        adapter.adelete_by_source_url.assert_not_awaited()

    def test_passages_without_english_are_left_out(self):
        doc = create_document(filename="gazette.pdf", source_url="https://x/g.pdf")
        adapter = AsyncMock()
        english = "A person who makes taxable supplies shall register for tax. " * 16
        amharic = "ታክስ የሚከፈልበት አቅርቦት የሚያከናውን ሰው ለታክስ መመዝገብ አለበት። " * 18

        written = async_to_sync(embed_document)(
            doc, f"{english}\n\n{amharic}", adapter=adapter
        )

        stored = [c for c_ in adapter.aadd_documents.mock_calls for c in c_.args[0]]
        self.assertEqual(written, len(stored))
        self.assertTrue(stored)
        for chunk in stored:
            self.assertIn("taxable supplies", chunk.page_content)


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
