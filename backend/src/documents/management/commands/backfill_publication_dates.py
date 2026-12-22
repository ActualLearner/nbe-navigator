"""Backfill Document.publication_date from stored markdown and titles.

Re-parses dates without re-downloading PDFs (issue #59). Also blanks
content-free "## Page N" markdown skeletons left behind by earlier extractor
versions for scanned PDFs, so the UI shows its "no extracted text" state
instead of a wall of empty page headings.
"""

from datetime import date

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
        examined = dated = undated = 0
        dates_written = skeletons_blanked = 0

        for doc in Document.objects.all().iterator(chunk_size=50):
            examined += 1
            updates: dict[str, date | str | None] = {}

            # Full re-derivation (#94): the parser's ranking changed, so a
            # stored date that no longer parses (e.g. a title listing-date
            # demoted below content/path dates) is cleared, not kept.
            parsed = parse_publication_date(
                doc.extracted_markdown,
                title=doc.title,
                upload_year=doc.upload_year,
                upload_month=doc.upload_month,
            )
            if parsed:
                dated += 1
            else:
                undated += 1
            if doc.publication_date != parsed:
                updates["publication_date"] = parsed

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
                f"{dated} with parsed dates ({dates_written} values written), "
                f"{undated} undated, "
                f"{skeletons_blanked} empty markdown skeletons blanked."
            )
        )
