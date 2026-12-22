import logging
import re
from io import StringIO
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase

from chat.evals.retrieval import RetrievalCase, load_cases, run_cases
from core.document import Chunk

CASE = RetrievalCase(
    id="fact-01",
    kind="fact",
    question="How much cash can I withdraw?",
    expected=("https://nbe.gov.et/fis-03.pdf",),
    passage=r"200,000\.00 .* per day",
)


def _chunk(text, url="https://nbe.gov.et/fis-03.pdf"):
    return Chunk(page_content=text, metadata={"source_url": url})


class RetrievalEvalTests(SimpleTestCase):
    def _ranks(self, *chunks):
        result = async_to_sync(run_cases)([CASE], AsyncMock(return_value=list(chunks)))[
            0
        ]
        return result.document_rank, result.passage_rank

    def test_the_right_document_and_the_right_passage_are_ranked_apart(self):
        answer = "Birr 200,000.00 (two\nhundred thousand)  per day"
        self.assertEqual(
            self._ranks(
                _chunk(answer, url="https://nbe.gov.et/other.pdf"),
                _chunk("Short title"),
                _chunk(answer),
            ),
            (2, 3),
        )
        self.assertEqual(self._ranks(_chunk("Short title")), (1, None))
        self.assertEqual(self._ranks(), (None, None))

    def test_cases_are_usable(self):
        cases = load_cases()
        self.assertEqual(len({case.id for case in cases}), len(cases))
        for case in cases:
            with self.subTest(case=case.id):
                self.assertTrue(case.expected)
                re.compile(case.passage)

    def _run(self, search, **options):
        out = StringIO()
        store = AsyncMock(asearch=search)
        command = "chat.management.commands.run_retrieval_eval"
        with (
            patch(f"{command}.load_cases", return_value=[CASE]),
            patch(f"{command}.get_vector_store", AsyncMock(return_value=store)),
        ):
            call_command("run_retrieval_eval", stdout=out, **options)
        return out.getvalue()

    def test_command_reports_misses_and_enforces_a_minimum(self):
        search = AsyncMock(return_value=[_chunk("Short title")])
        output = self._run(search)
        self.assertIn("fact-01  document only: How much cash", output)
        self.assertIn("documents 1/1, passages 0/1", output)
        with self.assertRaisesMessage(CommandError, "Expected 1 passages"):
            self._run(search, min_passages=1)

    def test_command_refuses_to_score_the_keyword_fallback(self):
        async def search(question, k):
            logging.getLogger("core.pgvector_store").warning("Query embedding failed")
            return [_chunk("200,000.00 per day")]

        with self.assertRaisesMessage(CommandError, "could not be embedded"):
            self._run(search)
