import os

from asgiref.sync import async_to_sync
from core.vector_store import get_vector_store
from django.test import TestCase
from documents.models import Document
from documents.services.embedder import embed_document


class EmbedderIdempotencyTests(TestCase):
    def test_embed_document_idempotent(self):
        """Embedding the same document twice should not duplicate vectors and should mark embedded."""
        # ensure test adapter
        os.environ["VECTOR_ADAPTER"] = "dummy"

        doc = Document.objects.create(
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
