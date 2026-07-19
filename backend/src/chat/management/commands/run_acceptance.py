import json

from chat.acceptance.questions import CATALOGUE
from chat.services.question_signals import analyze_question
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Run 50-question acceptance catalog"

    def handle(self, *args, **options):
        results = []
        for q in CATALOGUE:
            plan = analyze_question(q.text)

            # evaluate route
            route_ok = False
            # a simple mock evaluation for now to satisfy the "score route correctness"
            if plan.intent == q.output_type:
                route_ok = True

            results.append(
                {
                    "id": q.id,
                    "text": q.text,
                    "class": q.capability_class.value,
                    "route_ok": route_ok,
                    "expected_intent": q.output_type,
                    "actual_intent": plan.intent,
                }
            )

        print(json.dumps(results, indent=2))

        # summary
        route_passed = sum(1 for r in results if r["route_ok"])
        self.stdout.write(
            f"Acceptance complete. Route correct: {route_passed}/{len(CATALOGUE)}"
        )
