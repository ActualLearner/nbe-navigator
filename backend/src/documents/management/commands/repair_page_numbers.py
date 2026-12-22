"""Correct page numbers in text extracted before #269, and record them on chunks.

The old extractor wrote every ``## Page N`` heading one too high and left a
``--- end of page=K ---`` line (counting from 0) in the text. Both went into the
stored chunks. This rewrites the text in place, without new embeddings: dropping
a separator and changing a digit does not change what a chunk means.

The separators also made scanned PDFs look like they had text. Those lose the
chunks and the summary that were made from page markers alone.

Embedding passes that overlapped, before they took a lock (#200), stored some
chunks more than once. The extra copies go, so they stop crowding search results.

Safe to run again: a corrected document no longer matches.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from core.vector_store import VECTOR_TABLE
from documents.models import Document
from documents.services.chunking import PAGE_HEADING_RE, TextChunk, split_markdown
from documents.services.embedding_lock import embedding_run_lock
from documents.services.extractor import markdown_has_content, normalize_text

SEPARATOR_RE = re.compile(r"^--- end of page=(\d+) ---[ \t]*$", re.MULTILINE)


def has_old_page_numbers(markdown: str) -> bool:
    """True when every page has both its wrong heading and its separator."""
    headings = [int(number) for number in PAGE_HEADING_RE.findall(markdown)]
    separators = [int(number) for number in SEPARATOR_RE.findall(markdown)]
    return bool(separators) and headings == [number + 2 for number in separators]


def correct_text(text: str) -> str:
    text = SEPARATOR_RE.sub("", text)
    text = PAGE_HEADING_RE.sub(lambda m: f"## Page {int(m.group(1)) - 1}", text)
    return normalize_text(text)


def correct_chunk(chunk: TextChunk) -> TextChunk:
    if chunk.page is None or chunk.page_end is None:
        return chunk
    # Text above the first heading was given that heading's page.
    return TextChunk(correct_text(chunk.text), chunk.page - 1, chunk.page_end - 1)


class Command(BaseCommand):
    help = "Correct page numbers in extracted text and record them on stored chunks."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run", action="store_true", help="Report without changing anything."
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        totals: Counter[str] = Counter()
        # An embedding pass would store chunks of the text being rewritten.
        with embedding_run_lock() as acquired:
            if not acquired:
                raise CommandError("An embedding pass is running. Try again later.")
            paged = Document.objects.filter(extracted_markdown__contains="## Page ")
            for pk in list(paged.values_list("pk", flat=True)):
                with transaction.atomic():
                    totals += self._repair(Document.objects.get(pk=pk), dry_run)
        prefix = "[dry run] " if dry_run else ""
        counts = ", ".join(f"{name}={totals[name]}" for name in sorted(totals))
        self.stdout.write(f"{prefix}Done: {counts or 'nothing to do'}")

    def _repair(self, document: Document, dry_run: bool) -> Counter[str]:
        markdown = document.extracted_markdown or ""
        old = has_old_page_numbers(markdown)
        if not old and SEPARATOR_RE.search(markdown):
            self.stderr.write(f"document {document.pk}: pages do not line up, skipped")
            return Counter(documents_skipped=1)

        with connection.cursor() as cursor:
            cursor.execute(
                f"SELECT langchain_id, content, langchain_metadata ? 'page'"
                f" FROM {VECTOR_TABLE} WHERE langchain_metadata->>'source_url' = %s",
                [document.source_url],
            )
            rows = cursor.fetchall()
        if not old and all(has_page for _, _, has_page in rows):
            return Counter()

        # Rows with equal text are interchangeable, so any one of them will do.
        ids_by_text = defaultdict(list)
        for row_id, content, _ in rows:
            ids_by_text[content].append(row_id)
        updates, empty = [], []
        chunks = split_markdown(markdown) if rows else []
        for chunk in chunks:
            if not ids_by_text[chunk.text]:
                continue
            row_id = ids_by_text[chunk.text].pop()
            fixed = correct_chunk(chunk) if old else chunk
            if markdown_has_content(fixed.text):
                pages = json.dumps(fixed.page_metadata())
                updates.append((fixed.text, pages, row_id))
            else:
                empty.append(row_id)
        # Left over: more copies of a chunk than the text has, or text it lacks.
        copies = [i for text in {c.text for c in chunks} for i in ids_by_text.pop(text)]
        unmatched = sum(len(ids) for ids in ids_by_text.values())
        if unmatched:
            self.stderr.write(
                f"document {document.pk}: {unmatched} of {len(rows)} stored chunks"
                " are not in its text"
            )

        corrected = correct_text(markdown) if old else markdown
        no_text = not markdown_has_content(corrected)
        if not dry_run:
            with connection.cursor() as cursor:
                cursor.executemany(
                    f"UPDATE {VECTOR_TABLE} SET content = %s, langchain_metadata ="
                    " (langchain_metadata - 'page' - 'page_end') || %s::jsonb"
                    " WHERE langchain_id = %s",
                    updates,
                )
                cursor.execute(
                    f"DELETE FROM {VECTOR_TABLE} WHERE langchain_id = ANY(%s)",
                    [empty + copies],
                )
            stored = Document.objects.filter(pk=document.pk)
            if old and no_text:
                # A scan. Its page markers passed for text, so it was indexed and
                # summarized from nothing. "" is what a scan gets today.
                stored.update(extracted_markdown="", summary="", embedded=False)
            elif old:
                stored.update(extracted_markdown=corrected)
        return Counter(
            documents_corrected=int(old),
            documents_without_text=int(no_text),
            summaries_of_nothing_cleared=int(no_text and bool(document.summary)),
            chunks_updated=len(updates),
            chunks_removed_empty=len(empty),
            chunks_removed_copies=len(copies),
            chunks_unmatched=unmatched,
        )
