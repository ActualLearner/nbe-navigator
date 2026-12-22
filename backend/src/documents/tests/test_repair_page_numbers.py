"""One-time correction of page numbers in stored text and chunks (#269)."""

import json
import uuid
from io import StringIO
from unittest.mock import patch

from django.core.management import CommandError, call_command
from django.db import connection
from django.test import TestCase

from core.vector_store import VECTOR_TABLE
from documents.services.chunking import split_markdown

from .factories import create_document


def _old_text(*pages: str) -> str:
    """Text as the old extractor wrote it."""
    blocks = [
        f"## Page {index + 2}\n\n{text}\n\n--- end of page={index} ---"
        for index, text in enumerate(pages)
    ]
    return "\n\n".join(["# Directive", *blocks])


LONG = "\n\n".join(f"Rule {i} on reserve accounts at the bank." for i in range(40))


class RepairPageNumbersTests(TestCase):
    def setUp(self):
        with connection.cursor() as cursor:
            # The columns the command uses, without the vector extension.
            cursor.execute(f"DROP TABLE IF EXISTS {VECTOR_TABLE}")
            cursor.execute(
                f"CREATE TABLE {VECTOR_TABLE} (langchain_id uuid PRIMARY KEY,"
                " content text NOT NULL, langchain_metadata jsonb NOT NULL)"
            )

    def _document(self, markdown: str, name: str = "a", **fields):
        document = create_document(
            filename=f"{name}.pdf",
            source_url=f"https://nbe.gov.et/{name}.pdf",
            extracted_markdown=markdown,
            **fields,
        )
        self._store(document, *[chunk.text for chunk in split_markdown(markdown)])
        return document

    def _store(self, document, *texts: str) -> None:
        metadata = json.dumps({"source_url": document.source_url, "source": "nbe"})
        with connection.cursor() as cursor:
            for text in texts:
                cursor.execute(
                    f"INSERT INTO {VECTOR_TABLE} VALUES (%s, %s, %s)",
                    [uuid.uuid4(), text, metadata],
                )

    def _rows(self) -> list[tuple[str, dict]]:
        with connection.cursor() as cursor:
            cursor.execute(
                f"SELECT content, langchain_metadata::text FROM {VECTOR_TABLE}"
                " ORDER BY (langchain_metadata->>'page')::int, content"
            )
            return [(content, json.loads(meta)) for content, meta in cursor.fetchall()]

    def _run(self, *args: str) -> tuple[str, str]:
        out, err = StringIO(), StringIO()
        call_command("repair_page_numbers", *args, stdout=out, stderr=err)
        return out.getvalue(), err.getvalue()

    def test_corrects_the_text_and_records_pages_on_chunks(self):
        document = self._document(_old_text("Short first page.", LONG))
        out, err = self._run()

        document.refresh_from_db()
        self.assertEqual(
            document.extracted_markdown,
            f"# Directive\n\n## Page 1\n\nShort first page.\n\n## Page 2\n\n{LONG}",
        )
        rows = self._rows()
        self.assertGreater(len(rows), 1)
        for content, metadata in rows:
            self.assertNotIn("end of page", content)
            self.assertIn(content, document.extracted_markdown)
            self.assertEqual(metadata["source"], "nbe")
        self.assertEqual((rows[0][1]["page"], rows[0][1]["page_end"]), (1, 2))
        self.assertEqual(rows[-1][1]["page"], 2)
        self.assertNotIn("page_end", rows[-1][1])
        self.assertIn(f"chunks_updated={len(rows)}, documents_corrected=1", out)
        self.assertEqual(err, "")

    def test_running_again_changes_nothing(self):
        document = self._document(_old_text("One.", LONG))
        self._run()
        document.refresh_from_db()
        before = (document.extracted_markdown, self._rows())
        out, _ = self._run()
        document.refresh_from_db()
        self.assertEqual((document.extracted_markdown, self._rows()), before)
        self.assertIn("nothing to do", out)

    def test_dry_run_reports_and_changes_nothing(self):
        document = self._document(_old_text("One.", LONG))
        before = self._rows()
        out, _ = self._run("--dry-run")
        self.assertIn("[dry run] Done:", out)
        self.assertIn("documents_corrected=1", out)
        document.refresh_from_db()
        self.assertIn("end of page=0", document.extracted_markdown)
        self.assertEqual(self._rows(), before)

    def test_text_that_was_already_right_only_gains_pages_on_chunks(self):
        markdown = "# Directive\n\n## Page 1\n\nThe right page."
        document = self._document(markdown)
        self._run()
        document.refresh_from_db()
        self.assertEqual(document.extracted_markdown, markdown)
        ((content, metadata),) = self._rows()
        self.assertEqual((content, metadata["page"]), (markdown, 1))

    def test_a_scanned_pdf_loses_what_was_made_from_page_markers(self):
        document = self._document(
            _old_text("", ""), summary="Appears to be an empty template.", embedded=True
        )
        out, _ = self._run()
        document.refresh_from_db()
        self.assertEqual((document.extracted_markdown, document.summary), ("", ""))
        self.assertFalse(document.embedded)
        self.assertEqual(self._rows(), [])
        self.assertIn("summaries_of_nothing_cleared=1", out)

    def test_removes_extra_copies_but_keeps_text_the_document_repeats(self):
        # The same page twice, stored by two overlapping embedding passes.
        page = "\n\n".join(f"Clause {i} of the form." for i in range(80))
        markdown = _old_text(page, page)
        document = self._document(markdown)
        chunks = split_markdown(markdown)
        self._store(document, *[chunk.text for chunk in chunks])
        out, err = self._run()

        self.assertEqual(len(self._rows()), len(chunks))
        self.assertIn(f"chunks_removed_copies={len(chunks)}", out)
        self.assertEqual(err, "")
        self.assertTrue(all("page" in metadata for _, metadata in self._rows()))

    def test_reports_a_stored_chunk_that_is_not_in_the_text(self):
        document = self._document(_old_text("One."))
        self._store(document, "Left over from an older version.")
        out, err = self._run()
        self.assertIn("chunks_unmatched=1", out)
        self.assertIn(f"document {document.pk}: 1 of 2 stored chunks", err)

    def test_skips_text_whose_pages_do_not_line_up(self):
        markdown = _old_text("One.", "Two.").replace("## Page 3", "## Page 7")
        document = self._document(markdown)
        _, err = self._run()
        document.refresh_from_db()
        self.assertEqual(document.extracted_markdown, markdown)
        self.assertIn("skipped", err)

    def test_refuses_to_run_during_an_embedding_pass(self):
        target = "documents.management.commands.repair_page_numbers.embedding_run_lock"
        with patch(target) as lock:
            lock.return_value.__enter__.return_value = False
            with self.assertRaisesMessage(CommandError, "embedding pass is running"):
                self._run()
