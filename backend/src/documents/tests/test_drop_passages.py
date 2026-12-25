from io import StringIO
from unittest.mock import AsyncMock, patch

from django.core.management import call_command
from django.test import TestCase

from core.pgvector_store import PgVectorStore, PruneResult
from core.vector_store import ProductionVectorAdapter
from documents.tests.factories import create_document

COMMAND = "documents.management.commands.drop_passages_without_english"


class DropPassagesWithoutEnglishTests(TestCase):
    def setUp(self):
        self.table = create_document(
            title="Table",
            source_url="https://nbe.gov.et/files/table.pdf",
            embedded=True,
            extracted_markdown="24.6 22.3",
        )
        self.store = AsyncMock(spec=PgVectorStore)
        self.store.aprune.return_value = PruneResult(
            refused=3, kept=5, emptied=[self.table.source_url]
        )

    def run_command(self, **options) -> str:
        out = StringIO()
        adapter = ProductionVectorAdapter(self.store)
        with patch(f"{COMMAND}.get_vector_store", AsyncMock(return_value=adapter)):
            call_command("drop_passages_without_english", stdout=out, **options)
        self.table.refresh_from_db()
        return out.getvalue()

    def test_a_document_without_passages_is_no_longer_searchable(self):
        self.assertIn("dropped 3 passages, 5 stay", self.run_command())
        self.assertFalse(self.table.embedded or self.table.english_extracted)
        keep = self.store.aprune.await_args.args[0]
        self.assertTrue(keep("The rate of tax is given below."))
        self.assertFalse(keep("Q.II 24.6 22.3 33.5 27.3"))

    def test_a_dry_run_changes_nothing(self):
        self.assertIn("would drop 3 passages", self.run_command(dry_run=True))
        self.assertTrue(self.table.embedded)
        self.assertFalse(self.store.aprune.await_args.kwargs["delete"])
