"""Deterministic question-signal extraction and query-plan building."""

from chat.services.question_signals import analyze_question, analyze_question_plan
from django.test import TestCase

from .helpers import TODAY as _TODAY


class QuestionSignalsTests(TestCase):
    def test_pure_count_is_not_a_content_question(self):
        s = analyze_question("How many documents do you have?", today=_TODAY)
        self.assertTrue(s.wants_count)
        self.assertFalse(s.is_content_question)
        self.assertTrue(s.has_structured_intent)

    def test_count_with_content_marker_stays_content_question(self):
        s = analyze_question(
            "How many directives are there and what do they require?", today=_TODAY
        )
        self.assertTrue(s.wants_count)
        self.assertIn("Directives", s.categories)
        # "what ... require" is a content marker → semantic retrieval should run.
        self.assertTrue(s.is_content_question)

    def test_availability_and_category_detection(self):
        s = analyze_question(
            "Do you have any public notices about mobile money?", today=_TODAY
        )
        self.assertTrue(s.wants_availability)
        self.assertIn("Public Notice", s.categories)

    def test_quarterly_reports_map_to_quarterly_bulletin(self):
        s = analyze_question("How many of them are quarterly reports?", today=_TODAY)
        self.assertTrue(s.wants_count)
        self.assertEqual(s.categories, ("Quarterly Bulletin",))

    def test_annual_reports_alias(self):
        s = analyze_question("How many annual reports has NBE published?", today=_TODAY)
        self.assertTrue(s.wants_count)
        self.assertIn("Annual Report", s.categories)

    def test_financial_stability_alias(self):
        s = analyze_question(
            "Do you have a financial stability report from 2022?", today=_TODAY
        )
        self.assertTrue(s.wants_availability)
        self.assertIn("Financial Stability Report", s.categories)

    def test_last_month_window(self):
        s = analyze_question(
            "How many documents were released last month?", today=_TODAY
        )
        self.assertIsNotNone(s.date_window)
        self.assertEqual(
            (s.date_window.start_year, s.date_window.start_month), (2026, 5)
        )
        self.assertEqual((s.date_window.end_year, s.date_window.end_month), (2026, 5))

    def test_this_quarter_window_capped_at_current_month(self):
        s = analyze_question("Which directives came out this quarter?", today=_TODAY)
        self.assertEqual(s.date_window.start_month, 4)  # Q2 starts in April
        self.assertEqual(s.date_window.end_month, 6)  # capped at June (today)

    def test_explicit_year(self):
        s = analyze_question("Show me regulations from 2023", today=_TODAY)
        self.assertEqual(s.date_window.start_year, 2023)
        self.assertEqual(s.date_window.end_year, 2023)

    def test_plain_content_question_has_no_structured_intent(self):
        s = analyze_question(
            "What are the minimum capital requirements for payment issuers?",
            today=_TODAY,
        )
        self.assertFalse(s.has_structured_intent)
        self.assertTrue(s.is_content_question)


class ScopedPlanTests(TestCase):
    """analyze_question_plan must fold explicit_document_ids into the plan and
    flag conversation scope from ids or scope-marker phrasing (issue #41)."""

    def test_explicit_ids_populate_plan_and_set_scope(self):
        plan = analyze_question_plan(
            "Summarize this document", today=_TODAY, explicit_document_ids=(5,)
        )
        self.assertEqual(plan.explicit_document_ids, (5,))
        self.assertTrue(plan.conversation_scope)

    def test_scope_markers_set_scope_without_ids(self):
        for text in (
            "What does this directive say about minimum capital?",
            "Answer using only this document",
            "What does section 4 require?",
        ):
            plan = analyze_question_plan(text, today=_TODAY)
            self.assertTrue(
                plan.conversation_scope, f"expected conversation_scope for {text!r}"
            )
            self.assertEqual(plan.explicit_document_ids, ())

    def test_non_scoped_question_unchanged(self):
        plan = analyze_question_plan(
            "What are the minimum capital requirements for payment issuers?",
            today=_TODAY,
        )
        self.assertFalse(plan.conversation_scope)
        self.assertEqual(plan.explicit_document_ids, ())

    def test_ids_accept_any_iterable_and_normalize_to_tuple(self):
        plan = analyze_question_plan(
            "Summarize this document", today=_TODAY, explicit_document_ids=[7, 9]
        )
        self.assertEqual(plan.explicit_document_ids, (7, 9))
