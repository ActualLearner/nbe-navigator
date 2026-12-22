"""Merge files that an institution uploaded twice into one library entry.

The harvest does this for every new file. This command does it for the files
registered before that, and is safe to repeat.
"""

from django.core.management.base import BaseCommand

from documents.models import Document
from documents.services.republished import earlier_entry, merge_republished


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        merged = 0
        laws = Document.objects.publications().exclude(reference="")
        for pk in list(laws.order_by("pk").values_list("pk", flat=True)):
            document = Document.objects.get(pk=pk)
            entry = (
                earlier_entry(document)
                if options["dry_run"]
                else merge_republished(document)
            )
            if entry is None:
                continue
            merged += 1
            self.stdout.write(f"{pk} into {entry.pk}: {document.title}")
        self.stdout.write(
            f"{'would merge' if options['dry_run'] else 'merged'} {merged} files"
        )
