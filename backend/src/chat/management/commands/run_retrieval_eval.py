import logging

from asgiref.sync import async_to_sync
from django.core.management.base import BaseCommand, CommandError

from chat.evals.retrieval import load_cases, run_cases
from chat.services.rag_chain import RETRIEVAL_K
from core.vector_store import get_vector_store


class _Warnings(logging.Handler):
    """Counts searches that fell back to keywords: they say nothing about vectors."""

    count = 0

    def emit(self, record):
        self.count += 1


class Command(BaseCommand):
    help = (
        "Measure how often search finds the passage that answers a question. "
        "Read-only. Spends one Gemini embedding per case, of the 1,000 a day."
    )

    def add_arguments(self, parser):
        parser.add_argument("--k", type=int, default=RETRIEVAL_K, help="chunks read")
        parser.add_argument(
            "--min-passages", type=int, default=0, help="fail below this many"
        )

    def handle(self, *args, **options):
        cases = load_cases()
        fallbacks = _Warnings(level=logging.WARNING)
        store_logger = logging.getLogger("core.pgvector_store")
        store_logger.addHandler(fallbacks)
        try:
            results = async_to_sync(self._run)(cases, options["k"])
        finally:
            store_logger.removeHandler(fallbacks)
        if fallbacks.count:
            raise CommandError(
                f"{fallbacks.count} questions could not be embedded. "
                "Try again after the quota resets at 08:00 UTC."
            )

        for result in results:
            if result.passage_rank is None:
                found = "document only" if result.document_rank else "nothing"
                self.stdout.write(f"{result.case.id}  {found}: {result.case.question}")
        total = len(results)
        documents = sum(r.document_rank is not None for r in results)
        passages = sum(r.passage_rank is not None for r in results)
        self.stdout.write(
            f"documents {documents}/{total}, passages {passages}/{total}, "
            f"{options['k']} chunks per question"
        )
        if passages < options["min_passages"]:
            raise CommandError(f"Expected {options['min_passages']} passages.")

    async def _run(self, cases, k):
        store = await get_vector_store()
        return await run_cases(cases, lambda question: store.asearch(question, k=k))
