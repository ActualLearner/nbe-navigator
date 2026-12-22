"""Read files without a real text layer by OCR, and redo summaries that say nothing.

SBB/94/2025 has 72 scanned pages with a page number as their only text. It passed for
a document with text, so search held page numbers instead of the directive. Others got
summaries such as "a nonsensical mix of random characters", or one in Amharic.
"""

import re

from django.db import migrations

from documents.services.language_filter import (
    ethiopic_ratio,
    lacks_text_layer,
    readable_text,
)

# As in documents.services.summarizer on the day of this migration.
READABLE_FOR_A_SUMMARY = 600
# What the summaries of unreadable files said.
ABOUT_THE_FILE = re.compile(
    r"spam PDF|partially corrupted|scanned pages and web viewer|containing administrative or",
    re.IGNORECASE,
)


def reread(apps, schema_editor):
    Document = apps.get_model("documents", "Document")
    with_text = Document.objects.exclude(extracted_markdown__isnull=True).exclude(
        extracted_markdown=""
    )
    # One at a time: the texts are up to 700 KB each, and the dyno has 512 MB.
    for pk in list(with_text.values_list("pk", flat=True)):
        document = Document.objects.only(
            "extracted_markdown", "summary", "ocr_at", "doc_kind"
        ).get(pk=pk)
        text, summary = document.extracted_markdown, document.summary or ""
        row = Document.objects.filter(pk=pk)
        if (
            document.doc_kind == "file"
            and document.ocr_at is None
            and lacks_text_layer(text)
        ):
            row.update(
                extracted_markdown="",
                english_extracted=True,
                summary=None,
                embedded=False,
            )
        elif summary and (
            ethiopic_ratio(summary) > 0.3
            or ABOUT_THE_FILE.search(summary)
            or len(readable_text(text)) < READABLE_FOR_A_SUMMARY
        ):
            row.update(summary=None)


class Migration(migrations.Migration):
    dependencies = [("documents", "0022_original_title")]

    operations = [migrations.RunPython(reread, migrations.RunPython.noop)]
