"""Take passages that no question can find out of the search index.

Rows of bare figures and text in fonts from before Unicode. New documents leave them
out (documents.services.embedder); this does it for the ones embedded before that. It
calls no provider and is safe to repeat.
"""

from asgiref.sync import async_to_sync
from django.core.management.base import BaseCommand

from core.vector_store import ProductionVectorAdapter, get_vector_store
from documents.models import Document
from documents.services.language_filter import has_english


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        delete = not options["dry_run"]
        result = async_to_sync(self._prune)(delete)
        emptied = Document.objects.filter(source_url__in=result.emptied)
        for title in emptied.values_list("title", flat=True):
            self.stdout.write(f"no passage left: {title}")
        if delete:
            # As if it were embedded today: without English it leaves the queue.
            emptied.update(embedded=False, english_extracted=False)
        self.stdout.write(
            f"{'dropped' if delete else 'would drop'} {result.refused} passages, "
            f"{result.kept} stay"
        )

    async def _prune(self, delete: bool):
        store = await get_vector_store()
        assert isinstance(store, ProductionVectorAdapter)
        return await store.aprune(has_english, delete=delete)
