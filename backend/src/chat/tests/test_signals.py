"""One plan builder: question in, complete plan out."""

from chat.services.question_signals import build_plan
from django.test import TestCase

from .helpers import TODAY as _TODAY


class PlanIntentTests(TestCase):
    """Each intent class from the 50-question catalogue, question → plan."""

    def test_count_question(self):
        plan = build_plan("How many documents do you have?", today=_TODAY)
        self.assertEqual(plan.intent, "count")
        self.assertTrue(plan.wants_count)
        self.assertFalse(plan.wants_availability)
        self.assertFalse(plan.wants_list)
        self.assertTrue(plan.has_structured_intent)

    def test_availability_question(self):
        plan = build_plan(
            "Do you have any public notices about mobile money?", today=_TODAY
        )
        self.assertEqual(plan.intent, "availability")
        self.assertTrue(plan.wants_availability)
        self.assertIn("Public Notice", plan.categories)

    def test_list_question(self):
        plan = build_plan("List all directives about capital", today=_TODAY)
        self.assertEqual(plan.intent, "list")
        self.assertTrue(plan.wants_list)

    def test_summary_question(self):
        plan = build_plan("Summarize directive AMD/2024", today=_TODAY)
        self.assertEqual(plan.intent, "summary")

    def test_comparison_question(self):
        plan = build_plan(
            "Compare the 2023 and 2024 directives on lending limits", today=_TODAY
        )
        self.assertEqual(plan.intent, "comparison")

    def test_fact_question(self):
        plan = build_plan(
            "What are the minimum capital requirements for payment issuers?",
            today=_TODAY,
        )
        self.assertEqual(plan.intent, "fact")
        self.assertFalse(plan.has_structured_intent)

    def test_content_question_with_hardcoded_fact_override(self):
        # "what reporting / what penalties / what documents must" are fact
        # questions even though they carry list/content markers.
        plan = build_plan(
            "What reporting obligations does the directive impose?", today=_TODAY
        )
        self.assertEqual(plan.intent, "fact")


class PlanStructuredFieldsTests(TestCase):
    def test_date_window_and_categories_detected_once(self):
        plan = build_plan(
            "How many quarterly reports were released last month?", today=_TODAY
        )
        self.assertIsNotNone(plan.date_window)
        self.assertEqual(
            (plan.date_window.start_year, plan.date_window.start_month), (2026, 5)
        )
        self.assertEqual(plan.categories, ("Quarterly Bulletin",))

    def test_temporal_selection_latest(self):
        plan = build_plan("What is the latest directive?", today=_TODAY)
        self.assertEqual(plan.temporal_selection, "latest")

    def test_topic_text_present_only_for_content_questions(self):
        content = build_plan("What are the minimum capital requirements?", today=_TODAY)
        self.assertEqual(
            content.topic_text, "What are the minimum capital requirements?"
        )
        structural = build_plan("How many documents total?", today=_TODAY)
        self.assertIsNone(structural.topic_text)


class ScopedPlanTests(TestCase):
    """build_plan must fold explicit_document_ids into the plan and flag
    conversation scope from ids or scope-marker phrasing (issue #41)."""

    def test_explicit_ids_populate_plan_and_set_scope(self):
        plan = build_plan(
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
            plan = build_plan(text, today=_TODAY)
            self.assertTrue(
                plan.conversation_scope, f"expected conversation_scope for {text!r}"
            )
            self.assertEqual(plan.explicit_document_ids, ())

    def test_non_scoped_question_unchanged(self):
        plan = build_plan(
            "What are the minimum capital requirements for payment issuers?",
            today=_TODAY,
        )
        self.assertFalse(plan.conversation_scope)
        self.assertEqual(plan.explicit_document_ids, ())

    def test_ids_accept_any_iterable_and_normalize_to_tuple(self):
        plan = build_plan(
            "Summarize this document", today=_TODAY, explicit_document_ids=[7, 9]
        )
        self.assertEqual(plan.explicit_document_ids, (7, 9))
