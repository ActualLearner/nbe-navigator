from io import StringIO
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync
from django.core.management import call_command
from django.test import TestCase

from core.document import Chunk
from core.vector_store import DummyVectorAdapter
from documents.models import Document
from documents.services.republished import merge_republished
from documents.tests.factories import create_document

OLD = "https://nbe.gov.et/2026/11/EPD-01.pdf"
NEW = "https://nbe.gov.et/2026/11/EPD-01-1.pdf"
TEXT = " ".join(f"word{i}" for i in range(200))
CORRECTED = TEXT.replace("word7 ", "word7b ")


class MergeRepublishedTests(TestCase):
    def setUp(self):
        self.store = DummyVectorAdapter()
        patcher = patch(
            "documents.services.republished.get_vector_store",
            AsyncMock(return_value=self.store),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def _file(self, url, text=TEXT, **fields):
        document = create_document(
            filename=url.rsplit("/", 1)[1],
            source_url=url,
            extracted_markdown=text,
            **{"reference": "EPD/1/2026", "summary": "About money", **fields},
        )
        if document.embedded:
            async_to_sync(self.store.aadd_documents)(
                [Chunk(page_content=text, metadata={"source_url": url})]
            )
        return document

    def _passages(self):
        found = async_to_sync(self.store.asearch)("word1")
        return [(c.metadata["source_url"], c.page_content) for c in found]

    def test_the_known_entry_moves_to_the_new_address(self):
        entry = self._file(OLD, embedded=True)
        upload = self._file(NEW, CORRECTED, summary=None)

        self.assertEqual(merge_republished(upload), entry)

        entry.refresh_from_db()
        upload.refresh_from_db()
        self.assertEqual(
            (entry.source_url, entry.filename, entry.extracted_markdown, entry.summary),
            (NEW, "EPD-01-1.pdf", CORRECTED, "About money"),
        )
        self.assertEqual((upload.source_url, upload.doc_kind), (OLD, "duplicate"))
        self.assertEqual(list(Document.objects.publications()), [entry])
        # Still searchable, with vectors of the old text until they are redone.
        self.assertEqual(self._passages(), [(NEW, TEXT)])
        self.assertTrue(entry.embedded and entry.rough_vectors)

    def test_links_to_the_merged_row_open_the_entry(self):
        entry = self._file(OLD)
        upload = self._file(NEW)
        merge_republished(upload)

        response = self.client.get(f"/api/documents/{upload.pk}/")

        self.assertEqual(response.json()["id"], entry.pk)

    def test_the_newer_vectors_replace_the_older_ones(self):
        entry = self._file(OLD, embedded=True)
        upload = self._file(NEW, CORRECTED, embedded=True)

        merge_republished(upload)

        entry.refresh_from_db()
        self.assertEqual(self._passages(), [(NEW, CORRECTED)])
        self.assertTrue(entry.embedded)
        self.assertFalse(entry.rough_vectors)

    def test_other_files_stay_apart(self):
        self._file(OLD)
        for name, fields in {
            "guideline": {"text": TEXT + " guideline" * 40},
            "unread": {"text": ""},
            "other law": {"reference": "EPD/2/2026"},
            "no reference": {"reference": ""},
        }.items():
            with self.subTest(name):
                upload = self._file(f"https://nbe.gov.et/{name}.pdf", **fields)
                self.assertIsNone(merge_republished(upload))

    def test_the_command_merges_what_is_already_registered(self):
        entry = self._file(OLD)
        for number in (1, 2):
            self._file(f"https://nbe.gov.et/2026/12/EPD-01-{number}.pdf")

        def run(*args):
            out = StringIO()
            call_command("merge_republished", *args, stdout=out)
            return out.getvalue().splitlines()[-1]

        self.assertEqual(run("--dry-run"), "would merge 2 files")
        self.assertEqual(Document.objects.publications().count(), 3)
        self.assertEqual(run(), "merged 2 files")
        self.assertEqual(run(), "merged 0 files")
        entry.refresh_from_db()
        self.assertEqual(entry.source_url, "https://nbe.gov.et/2026/12/EPD-01-2.pdf")
