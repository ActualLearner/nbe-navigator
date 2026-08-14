"""ORM-backed structured retrieval (counts, availability, explicit ids)."""

import uuid

from chat.services.question_signals import analyze_question_plan
from chat.services.structured_retrieval import build_structured_context
from django.test import TestCase
from documents.tests.factories import create_document

from .helpers import TODAY as _TODAY


class StructuredRetrievalTests(TestCase):
    def _make(self, **kwargs):
        defaults = dict(filename="d.pdf", title="Doc", category="Directives")
        defaults.update(kwargs)
        # source_url must be unique per row.
        defaults.setdefault(
            "source_url", f"https://nbe.gov.et/files/{uuid.uuid4().hex}.pdf"
        )
        return create_document(**defaults)

    def test_counts_only_matching_category_and_window(self):
        self._make(category="Directives", upload_year=2026, upload_month=5, title="A")
        self._make(category="Directives", upload_year=2026, upload_month=5, title="B")
        self._make(category="Directives", upload_year=2026, upload_month=3, title="Old")
        self._make(category="Regulation", upload_year=2026, upload_month=5, title="Reg")

        plan = analyze_question_plan(
            "How many directives were released last month?", today=_TODAY
        )
        ctx = build_structured_context(plan)

        # Last month = May 2026, category Directives → only A and B.
        self.assertEqual(ctx.total_count, 2)
        titles = {d.title for d in ctx.matched_documents}
        self.assertEqual(titles, {"A", "B"})
        self.assertIn("May 2026", ctx.as_prompt_block())

    def test_empty_match_reports_zero(self):
        self._make(category="Directives", upload_year=2020, upload_month=1)
        plan = analyze_question_plan(
            "Do you have any guidelines from 2023?", today=_TODAY
        )
        ctx = build_structured_context(plan)
        self.assertTrue(ctx.is_empty)
        self.assertIn("No documents", ctx.as_prompt_block())

    def test_explicit_ids_win_over_category_and_date_filters(self):
        # The selected document is a Regulation from 2020; the question's
        # phrasing implies Directives + 2023. Explicit selection must win.
        picked = self._make(
            category="Regulation", upload_year=2020, upload_month=1, title="Picked"
        )
        self._make(
            category="Directives", upload_year=2023, upload_month=6, title="Decoy"
        )
        plan = analyze_question_plan(
            "Summarize this directive from 2023",
            today=_TODAY,
            explicit_document_ids=(picked.id,),
        )
        ctx = build_structured_context(plan)
        self.assertEqual(ctx.total_count, 1)
        self.assertEqual([d.id for d in ctx.matched_documents], [picked.id])
        self.assertEqual(ctx.source_urls(), [picked.source_url])
