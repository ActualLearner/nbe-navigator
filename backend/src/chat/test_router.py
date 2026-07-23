import unittest
from datetime import date

from chat.acceptance.questions import CATALOGUE
from chat.services.question_signals import analyze_question, analyze_question_plan

# Map a catalogue output_type to the plan.intent(s) that satisfy it. "scoped"
# follow-ups may legitimately resolve to either a targeted fact or a summary.
_OUTPUT_TYPE_TO_INTENTS = {
    "count": {"count"},
    "availability": {"availability"},
    "list": {"list"},
    "summary": {"summary"},
    "comparison": {"comparison"},
    "fact": {"fact"},
    "scoped": {"fact", "summary"},
}


class RouterCoverageTests(unittest.TestCase):
    """Enforce the 50-question acceptance catalogue as a real regression gate.

    Previously this test only *printed* failures, so any routing regression
    shipped green. It now asserts, failing CI with a per-question diff.
    """

    def test_router_coverage(self):
        failures = []
        today = date(2024, 7, 19)
        for q in CATALOGUE:
            signals = analyze_question(q.text, today=today)
            plan = analyze_question_plan(q.text, today=today)

            expected_structural_only = q.expected_route == "structural_only"
            expected_wants_count = q.output_type == "count"
            expected_wants_availability = q.output_type == "availability"
            expected_is_content = not expected_structural_only

            errors = []
            if signals.wants_count != expected_wants_count:
                errors.append(
                    f"wants_count: got {signals.wants_count}, "
                    f"expected {expected_wants_count}"
                )
            if signals.wants_availability != expected_wants_availability:
                errors.append(
                    f"wants_availability: got {signals.wants_availability}, "
                    f"expected {expected_wants_availability}"
                )
            if signals.is_content_question != expected_is_content:
                errors.append(
                    f"is_content_question: got {signals.is_content_question}, "
                    f"expected {expected_is_content}"
                )

            allowed_intents = _OUTPUT_TYPE_TO_INTENTS[q.output_type]
            if plan.intent not in allowed_intents:
                errors.append(
                    f"intent: got {plan.intent!r}, expected one of "
                    f"{sorted(allowed_intents)} for output_type {q.output_type!r}"
                )

            # Categories are only asserted where the catalogue pins them; a
            # question may additionally pick up an incidental category without
            # that being wrong.
            if q.expected_categories:
                if set(signals.categories) != set(q.expected_categories):
                    errors.append(
                        f"categories: got {sorted(signals.categories)}, "
                        f"expected {sorted(q.expected_categories)}"
                    )

            if q.expected_selection is not None:
                if plan.temporal_selection != q.expected_selection:
                    errors.append(
                        f"temporal_selection: got {plan.temporal_selection!r}, "
                        f"expected {q.expected_selection!r}"
                    )

            if errors:
                err_str = "; ".join(errors)
                failures.append(f"{q.id} ({q.capability_class.name}): {err_str}")

        self.assertEqual(
            failures,
            [],
            "Router classification failures:\n" + "\n".join(failures),
        )
