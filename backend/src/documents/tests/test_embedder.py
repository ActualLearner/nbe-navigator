"""Embedding pipeline: idempotency and the delete-before-add upsert seam."""

import os

from asgiref.sync import async_to_sync
from core.vector_store import get_vector_store
from django.test import TestCase
from documents.services.embedder import embed_document
from documents.tests.factories import create_document


class EmbedderIdempotencyTests(TestCase):
    def test_embed_document_idempotent(self):
        """Embedding the same document twice should not duplicate vectors.

        It should also leave the document marked embedded.
        """
        # ensure test adapter
        os.environ["VECTOR_ADAPTER"] = "dummy"

        doc = create_document(
            filename="test.pdf",
            title="Test",
            source_url="https://nbe.gov.et/files/test.pdf",
        )

        markdown = "# Title\n\nSome content about banking and policy." * 5

        # First embed
        async_to_sync(embed_document)(doc, markdown)
        doc.refresh_from_db()
        self.assertTrue(doc.embedded)

        # Capture store size after first embed
        adapter = async_to_sync(get_vector_store)()
        store_after_first = dict(adapter._store)
        self.assertIn(doc.filename, store_after_first)
        first_count = len(store_after_first[doc.filename])

        # Re-run embed (idempotent)
        async_to_sync(embed_document)(doc, markdown)
        doc.refresh_from_db()
        self.assertTrue(doc.embedded)

        adapter2 = async_to_sync(get_vector_store)()
        store_after_second = dict(adapter2._store)
        self.assertIn(doc.filename, store_after_second)
        second_count = len(store_after_second[doc.filename])

        # Counts should be identical (upsert, not duplicate)
        self.assertEqual(first_count, second_count)


class EmbedderUpsertSeamTests(TestCase):
    """embed_document must clear a document's previous chunks before adding
    new ones — on the production adapter this is what turns re-embedding from
    an append into an upsert."""

    def test_embed_document_deletes_previous_chunks_first(self):
        from unittest.mock import AsyncMock, patch

        doc = create_document(
            filename="upsert.pdf",
            title="Upsert",
            source_url="https://nbe.gov.et/files/upsert.pdf",
        )
        adapter = AsyncMock()
        with patch(
            "documents.services.embedder.get_vector_store", return_value=adapter
        ):
            async_to_sync(embed_document)(doc, "# Title\n\nBody content." * 10)

        adapter.adelete_by_source_url.assert_awaited_once_with(
            "https://nbe.gov.et/files/upsert.pdf"
        )
        adapter.aadd_documents.assert_awaited()
