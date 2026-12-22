"""Read again which laws each stored law repeals or amends.

Harvesting does this for new text. Run this once after `law_references` changes.
It reads one text at a time, downloads nothing and calls no model.
"""

from django.core.management.base import BaseCommand

from documents.models import Document
from documents.services.law_references import LAW_CATEGORY, law_fields


class Command(BaseCommand):
    help = "Re-read the laws that each stored law repeals or amends."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would change without writing.",
        )

    def handle(self, *args, **options):
        laws = Document.objects.publications().filter(
            category__iregex=LAW_CATEGORY.pattern
        )
        read = changed = 0
        for pk in list(laws.values_list("pk", flat=True)):
            document = Document.objects.get(pk=pk)
            fields = law_fields(document, document.extracted_markdown or "")
            read += 1
            if all(getattr(document, name) == value for name, value in fields.items()):
                continue
            changed += 1
            self.stdout.write(f"{pk} {document.title[:60]}: {fields}")
            if not options["dry_run"]:
                Document.objects.filter(pk=pk).update(**fields)
        verb = "would change" if options["dry_run"] else "changed"
        self.stdout.write(f"Read {read} laws, {verb} {changed}.")
