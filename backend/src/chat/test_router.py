import unittest
from datetime import date

from chat.acceptance.questions import CATALOGUE
from chat.services.question_signals import analyze_question


class RouterCoverageTests(unittest.TestCase):
    def test_router_coverage(self):
        failures = []
        today = date(2024, 7, 19)
        for q in CATALOGUE:
            signals = analyze_question(q.text, today=today)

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

            if errors:
                err_str = ", ".join(errors)
                failures.append(f"{q.id} ({q.capability_class.name}): {err_str}")

        if failures:
            print("Router classification failures:\n" + "\n".join(failures))
