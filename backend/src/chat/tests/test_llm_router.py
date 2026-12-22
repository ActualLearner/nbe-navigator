"""D21 LLM router adapter + D22 fallback semantics.

All Groq calls are mocked — CI makes zero external LLM calls.
"""

import json
from datetime import date
from unittest.mock import patch

from django.test import TestCase, override_settings

from chat.services import llm_router
from chat.services.llm_router import RouterError, llm_build_plan
from chat.services.question_signals import build_plan
from chat.services.structured_retrieval import build_structured_context
from core.prompts import AIMessage
from documents.tests import factories

from .helpers import TODAY as _TODAY


def _payload(**overrides) -> str:
    """A minimal valid router payload, overridden per test."""
    data = {
        "intents": ["count"],
        "temporal_selection": None,
        "categories": [],
        "date_windows": [],
        "is_content_question": False,
    }
    data.update(overrides)
    return json.dumps(data)


class FakeRouterClient:
    """Stands in for ChatGroq; records prompts and returns canned output."""

    def __init__(self, content: str | None = None, error: Exception | None = None):
        self.content = content
        self.error = error
        self.prompts: list[str] = []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        if self.error is not None:
            raise self.error
        return AIMessage(content=self.content or "")


def _client(content: str | None = None, error: Exception | None = None):
    fake = FakeRouterClient(content=content, error=error)
    return fake


class LLMRouterAdapterTests(TestCase):
    """llm_build_plan maps validated router JSON onto the QueryPlan shape."""

    def setUp(self):
        factories.seed_sources()

    @override_settings(ROUTER_MODE="llm")
    def test_valid_json_produces_plan(self):
        raw = _payload(intents=["count"], categories=["Directives"])
        with patch.object(llm_router, "_get_client", lambda: _client(raw)):
            plan = llm_build_plan("How many directives are there?")
        self.assertEqual(plan.intent, "count")
        self.assertTrue(plan.wants_count)
        self.assertEqual(plan.categories, ("Directives",))
        self.assertIsNone(plan.topic_text)

    @override_settings(ROUTER_MODE="llm")
    def test_subject_must_come_from_the_question(self):
        question = "How many directives cover Capital  Adequacy for banks?"
        for subject, expected in (
            ("capital adequacy", "capital adequacy"),
            (None, None),
            # Not in the question: the planner reads it from the question itself.
            ("liquidity", "capital adequacy for banks"),
            # Only the type of document, which the category already covers.
            ("how many directives", None),
        ):
            with self.subTest(subject=subject):
                raw = _payload(
                    intents=["count"],
                    categories=["Directives"],
                    is_content_question=False,
                    subject=subject,
                )
                with patch.object(
                    llm_router, "_get_client", lambda raw=raw: _client(raw)
                ):
                    self.assertEqual(build_plan(question).subject, expected)

    @override_settings(ROUTER_MODE="llm")
    def test_a_type_the_question_does_not_name_never_narrows_a_fact(self):
        for question, intents, expected in (
            ("What is the reserve requirement for banks?", ["fact"], ()),
            ("What does the regulation say about penalties?", ["fact"], "same"),
            # "Laws" is not a type here, but the guess is what makes it countable.
            ("How many banking laws are there?", ["count"], "same"),
        ):
            with self.subTest(question=question):
                raw = _payload(
                    intents=intents, categories=["Regulation"], is_content_question=True
                )
                with patch.object(
                    llm_router, "_get_client", lambda raw=raw: _client(raw)
                ):
                    plan = llm_build_plan(question)
                self.assertEqual(
                    plan.categories, ("Regulation",) if expected == "same" else expected
                )

    @override_settings(ROUTER_MODE="llm")
    def test_a_type_the_model_missed_comes_from_the_question(self):
        for question, about_content, expected in (
            (
                "How many directives are in the collection?",
                False,
                ("Directives", "Domestic Directives"),
            ),
            ("How many documents are there?", False, ()),
            # Here the words are part of the topic and not the type wanted.
            ("Which rules do banks' annual reports follow?", True, ()),
        ):
            with self.subTest(question=question):
                raw = _payload(is_content_question=about_content)
                with patch.object(
                    llm_router, "_get_client", lambda raw=raw: _client(raw)
                ):
                    plan = llm_build_plan(question)
                self.assertCountEqual(plan.categories, expected)

    @override_settings(ROUTER_MODE="llm")
    def test_build_plan_recovers_named_subject(self):
        raw = _payload(
            intents=["availability"],
            categories=["Directives"],
            is_content_question=False,
        )
        with patch.object(llm_router, "_get_client", lambda: _client(raw)):
            plan = build_plan("Do you have the Space Laser directive?")

        self.assertIsNone(plan.topic_text)
        self.assertEqual(plan.subject, "space laser")

    @override_settings(ROUTER_MODE="llm")
    def test_build_plan_availability_preserves_structured_question_filters(self):
        directive = factories.create_document(
            filename="fx.pdf",
            title="Foreign Exchange Directive",
            category="Directives",
            source_url="https://nbe.gov.et/fx.pdf",
            upload_year=2024,
            upload_month=3,
        )
        annual_report = factories.create_document(
            filename="March.pdf",
            title="Economic Review",
            category="Annual Report",
            source_url="https://nbe.gov.et/annual.pdf",
        )
        for question, category, content, windows, topic, expected_ids in (
            (
                "Do you have a directive about foreign exchange, "
                "and explain its requirements?",
                "Directives",
                True,
                [],
                "foreign exchange",
                [directive.id],
            ),
            (
                "Do you have any directives released in March 2024?",
                "Directives",
                False,
                [
                    {
                        "label": "March 2024",
                        "start_year": 2024,
                        "start_month": 3,
                        "end_year": 2024,
                        "end_month": 3,
                    }
                ],
                None,
                [directive.id],
            ),
            (
                "Do you have any annual reports?",
                "Annual Report",
                False,
                [],
                None,
                [annual_report.id],
            ),
            (
                "Do you have MAR-2024.pdf?",
                None,
                False,
                [],
                "mar-2024.pdf",
                [],
            ),
            (
                "Do you have March.pdf?",
                None,
                False,
                [],
                "march.pdf",
                [annual_report.id],
            ),
        ):
            with self.subTest(question=question):
                raw = _payload(
                    intents=["availability"],
                    categories=[category] if category else [],
                    is_content_question=content,
                    date_windows=windows,
                )
                with patch.object(
                    llm_router, "_get_client", lambda raw=raw: _client(raw)
                ):
                    plan = build_plan(question)
                ctx = build_structured_context(plan)

                self.assertEqual(plan.subject, topic)
                self.assertEqual(ctx.total_count, len(expected_ids))
                self.assertEqual(
                    [doc.id for doc in ctx.matched_documents], expected_ids
                )

    @override_settings(ROUTER_MODE="llm")
    def test_multiple_intents_and_date_windows(self):
        raw = _payload(
            intents=["list", "count"],
            categories=["Directives"],
            date_windows=[
                {
                    "label": "February 2026",
                    "start_year": 2026,
                    "start_month": 2,
                    "end_year": 2026,
                    "end_month": 2,
                },
                {
                    "label": "April 2026",
                    "start_year": 2026,
                    "start_month": 4,
                    "end_year": 2026,
                    "end_month": 4,
                },
            ],
            is_content_question=False,
        )
        with patch.object(llm_router, "_get_client", lambda: _client(raw)):
            plan = llm_build_plan(
                "List directives from February or April 2026 — how many?"
            )
        self.assertEqual(len(plan.date_windows), 2)
        # Backward-compatible accessor exposes the first window.
        self.assertEqual(plan.date_window.label, "February 2026")
        self.assertEqual(plan.intent, "count")  # precedence matches regex planner
        self.assertTrue(plan.wants_count)
        self.assertTrue(plan.wants_list)
        self.assertTrue(plan.has_structured_intent)

    @override_settings(ROUTER_MODE="llm")
    def test_content_question_carries_topic_text(self):
        question = "What are the minimum capital requirements?"
        raw = _payload(
            intents=["fact"],
            is_content_question=True,
        )
        with patch.object(llm_router, "_get_client", lambda: _client(raw)):
            plan = llm_build_plan(question)
        self.assertEqual(plan.topic_text, question)

    @override_settings(ROUTER_MODE="llm")
    def test_explicit_document_ids_folded_into_plan(self):
        raw = _payload(intents=["summary"], is_content_question=True)
        with patch.object(llm_router, "_get_client", lambda: _client(raw)):
            plan = llm_build_plan("Summarize this document", explicit_document_ids=(5,))
        self.assertEqual(plan.explicit_document_ids, (5,))
        self.assertTrue(plan.conversation_scope)


class LLMRouterValidationTests(TestCase):
    """Strict validation: any deviation raises RouterError (D22)."""

    def setUp(self):
        factories.seed_sources()

    def _run(self, content: str, question: str = "How many documents?"):
        with patch.object(llm_router, "_get_client", lambda: _client(content)):
            return llm_build_plan(question)

    def test_invalid_json_raises(self):
        with self.assertRaises(RouterError):
            self._run("this is not json at all")

    def test_non_object_json_raises(self):
        with self.assertRaises(RouterError):
            self._run('["count"]')

    def test_unknown_top_level_key_raises(self):
        raw = _payload(intents=["count"])
        raw = json.dumps({**json.loads(raw), "surprise": True})
        with self.assertRaises(RouterError):
            self._run(raw)

    def test_empty_intents_raise(self):
        with self.assertRaises(RouterError):
            self._run(_payload(intents=[]))

    def test_unknown_intent_raises(self):
        with self.assertRaises(RouterError):
            self._run(_payload(intents=["delete_all"]))

    def test_unknown_category_raises(self):
        with self.assertRaises(RouterError):
            self._run(_payload(categories=["Space Law"]))

    def test_bad_month_raises(self):
        bad_window = {
            "label": "Smarch",
            "start_year": 2026,
            "start_month": 13,
            "end_year": 2026,
            "end_month": 13,
        }
        with self.assertRaises(RouterError):
            self._run(_payload(date_windows=[bad_window]))

    def test_bad_temporal_selection_raises(self):
        with self.assertRaises(RouterError):
            self._run(_payload(temporal_selection="soonest"))

    def test_provider_error_wrapped_as_router_error(self):
        with patch.object(
            llm_router,
            "_get_client",
            lambda: _client(error=TimeoutError("groq timeout")),
        ):
            with self.assertRaises(RouterError):
                llm_build_plan("How many documents?")


@override_settings(ROUTER_MODE="llm")
class DispatcherFallbackTests(TestCase):
    """build_plan dispatches on ROUTER_MODE and falls back to regex (D22)."""

    def setUp(self):
        factories.seed_sources()

    def test_llm_failure_falls_back_to_regex_plan(self):
        question = "How many documents do you have?"
        with patch.object(
            llm_router,
            "_get_client",
            lambda: _client(error=RuntimeError("provider down")),
        ):
            plan = build_plan(question)
        # The fallback must equal what the regex planner produces alone.
        self.assertEqual(plan.intent, "count")
        self.assertTrue(plan.wants_count)

    def test_fallback_is_logged_with_reason(self):
        with self.assertLogs("chat.router", level="WARNING") as captured:
            with patch.object(
                llm_router,
                "_get_client",
                lambda: _client(content="{invalid"),
            ):
                plan = build_plan("List all directives")
        self.assertEqual(plan.intent, "list")
        joined = "\n".join(captured.output)
        self.assertIn("router fallback", joined)

    @override_settings(ROUTER_MODE="regex")
    def test_regex_mode_never_calls_the_llm(self):
        called = []
        sentinel = FakeRouterClient()

        def spy():
            called.append(True)
            return sentinel

        with patch.object(llm_router, "_get_client", spy):
            plan = build_plan(
                "How many directives were published last month?", today=_TODAY
            )
        self.assertEqual(called, [])
        self.assertEqual(plan.intent, "count")

    @override_settings(ROUTER_MODE="llm")
    def test_llm_mode_routes_through_the_adapter(self):
        raw = _payload(intents=["availability"], categories=["Public Notice"])
        seen = []

        def factory():
            seen.append(True)
            return _client(raw)

        with patch.object(llm_router, "_get_client", factory):
            plan = build_plan("Do you have any public notices about mobile money?")
        self.assertEqual(seen, [True])
        self.assertEqual(plan.intent, "availability")

    @override_settings(ROUTER_MODE="llm")
    def test_a_year_in_the_subject_does_not_limit_the_routed_plan(self):
        window = {
            "label": "2023/24",
            "start_year": 2023,
            "start_month": 7,
            "end_year": 2024,
            "end_month": 6,
        }
        raw = _payload(
            intents=["fact"], date_windows=[window], is_content_question=True
        )
        with patch.object(llm_router, "_get_client", lambda: _client(raw)):
            inflation = build_plan("What was the inflation rate in 2023/24?")
            published = build_plan("What did documents issued in 2023/24 cover?")
        self.assertEqual(inflation.date_windows, ())
        self.assertEqual(len(published.date_windows), 1)


class RegexPlannerBackwardCompatTests(TestCase):
    """The regex fallback keeps its public behavior byte-identical."""

    def setUp(self):
        factories.seed_sources()

    def test_regex_plan_exposes_date_window_accessor(self):
        plan = build_plan("How many documents were released last month?", today=_TODAY)
        self.assertIsNotNone(plan.date_window)
        self.assertEqual(
            (plan.date_window.start_year, plan.date_window.start_month), (2026, 5)
        )
        self.assertEqual(len(plan.date_windows), 1)

    def test_regex_plan_without_window(self):
        plan = build_plan("What are the capital requirements?", today=_TODAY)
        self.assertIsNone(plan.date_window)
        self.assertEqual(plan.date_windows, ())


class RouterPromptContractTests(TestCase):
    """The prompt carries everything validation depends on."""

    @override_settings(ROUTER_MODE="llm")
    def test_prompt_includes_today_and_active_categories(self):
        factories.seed_sources()
        holder: dict = {}

        class RecordingClient(FakeRouterClient):
            def invoke(self, prompt):
                holder["prompt"] = prompt
                return super().invoke(prompt)

        with patch.object(
            llm_router,
            "_get_client",
            lambda: RecordingClient(content=_payload()),
        ):
            llm_build_plan("How many documents?")

        prompt = holder.get("prompt", "")
        self.assertIn(str(date.today().year), prompt)
        self.assertIn("Directives", prompt)


class GroqClientContractTests(TestCase):
    """Verify that _get_client produces a client with synchronous invoke
    matching the router seam.
    """

    def test_get_client_provides_invoke_method(self):
        client = llm_router._get_client()
        self.assertTrue(hasattr(client, "invoke"))
        self.assertTrue(callable(client.invoke))
        self.assertTrue(hasattr(client, "ainvoke"))
        self.assertTrue(callable(client.ainvoke))

    @override_settings(ROUTER_MODE="llm")
    def test_groq_client_invoke_produces_plan_in_router(self):
        from unittest.mock import MagicMock

        factories.seed_sources()
        valid_json = _payload(intents=["count"])
        mock_groq = MagicMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content=valid_json))]
        mock_groq.chat.completions.create.return_value = mock_response

        with patch("groq.Groq", return_value=mock_groq), patch("groq.AsyncGroq"):
            plan = llm_build_plan("How many documents?")
            self.assertEqual(plan.intent, "count")
            self.assertTrue(plan.wants_count)
