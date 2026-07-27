"""Backfill Document.publication_date from stored markdown and titles.

Re-parses dates without re-downloading PDFs (issue #59). Also blanks
content-free "## Page N" markdown skeletons left behind by earlier extractor
versions for scanned PDFs, so the UI shows its "no extracted text" state
instead of a wall of empty page headings.
"""

from django.core.management.base import BaseCommand
from documents.models import Document
from documents.services.extractor import markdown_has_content
from documents.services.publication_date import parse_publication_date


class Command(BaseCommand):
    help = (
        "Parse publication dates from stored extracted markdown/titles and "
        "blank content-free markdown skeletons."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would change without writing.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        examined = content_dated = upload_path_only = undated = 0
        dates_written = skeletons_blanked = 0

        for doc in Document.objects.all().iterator(chunk_size=50):
            examined += 1
            updates = {}

            parsed = parse_publication_date(doc.extracted_markdown, title=doc.title)
            if parsed:
                content_dated += 1
                if doc.publication_date != parsed:
                    updates["publication_date"] = parsed
            elif doc.upload_year:
                upload_path_only += 1
            else:
                undated += 1

            if doc.extracted_markdown and not markdown_has_content(
                doc.extracted_markdown
            ):
                updates["extracted_markdown"] = ""
                skeletons_blanked += 1

            if updates and not dry_run:
                Document.objects.filter(pk=doc.pk).update(**updates)
            if "publication_date" in updates:
                dates_written += 1

        prefix = "[dry-run] " if dry_run else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"{prefix}{examined} documents examined: "
                f"{content_dated} with content/title-parsed dates "
                f"({dates_written} newly written), "
                f"{upload_path_only} with upload-path fallback only, "
                f"{undated} undated, "
                f"{skeletons_blanked} empty markdown skeletons blanked."
            )
        )
