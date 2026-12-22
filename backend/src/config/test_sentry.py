"""Sentry options (config/sentry.py): what an error report may carry."""

from __future__ import annotations

import json
from contextlib import contextmanager
from unittest.mock import patch

import httpx
import sentry_sdk
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from google import genai
from google.genai import types
from rest_framework.test import APIClient
from sentry_sdk.transport import Transport

from config import sentry


@contextmanager
def recording_sentry(*, trace_everything: bool = False):
    """Run Sentry with the production options; yield what it would send."""
    sent: list[dict] = []

    class Recorder(Transport):
        def capture_envelope(self, envelope):
            for item in envelope.items:
                if item.type in ("event", "transaction", "check_in"):
                    sent.append(item.payload.json)

    opts = sentry.options("https://public@o0.ingest.sentry.io/0")
    if trace_everything:
        opts["traces_sampler"] = lambda context: 1.0
    sentry_sdk.init(**opts, transport=Recorder)
    try:
        yield sent
    finally:
        sentry_sdk.flush()
        sentry_sdk.get_client().close()
        sentry_sdk.get_global_scope().set_client(None)


class SamplingTests(SimpleTestCase):
    def test_health_checks_are_never_traced(self):
        for context in (
            {"asgi_scope": {"path": "/api/health/"}},
            {"wsgi_environ": {"PATH_INFO": "/api/health/"}},
        ):
            self.assertEqual(sentry.traces_sampler(context), 0.0)

    def test_other_work_is_sampled(self):
        self.assertEqual(
            sentry.traces_sampler({"asgi_scope": {"path": "/api/documents/"}}),
            sentry.TRACES_SAMPLE_RATE,
        )
        self.assertEqual(
            sentry.traces_sampler({"transaction_context": {"op": "chat.answer"}}),
            sentry.TRACES_SAMPLE_RATE,
        )

    def test_a_parent_decision_is_kept(self):
        self.assertEqual(sentry.traces_sampler({"parent_sampled": True}), 1.0)
        self.assertEqual(sentry.traces_sampler({"parent_sampled": False}), 0.0)


class ErrorReportTests(TestCase):
    def test_a_failing_sign_in_reports_the_error_but_not_what_was_sent(self):
        email, code = "reader@example.com", "482913"
        with (
            recording_sentry() as sent,
            patch(
                "users.auth_views.consume_code",
                side_effect=RuntimeError("database fell over"),
            ),
        ):
            response = APIClient().post(
                "/api/auth/code/verify/",
                {"email": email, "code": code},
                format="json",
            )
        self.assertEqual(response.status_code, 500)

        errors = [event for event in sent if event.get("exception")]
        self.assertTrue(errors, "the failure should still be reported")
        report = json.dumps(errors)
        self.assertIn("database fell over", report)
        self.assertIn("/api/auth/code/verify/", report)
        self.assertNotIn(code, report)
        self.assertNotIn(email, report)
        for event in errors:
            # Sentry keeps an empty placeholder where the body would be.
            self.assertFalse(event.get("request", {}).get("data"))
            for exception in event["exception"]["values"]:
                for frame in exception.get("stacktrace", {}).get("frames", []):
                    self.assertNotIn("vars", frame)


class ScheduledSyncTests(TestCase):
    """Heroku Scheduler does not say when the hourly sync fails or stops."""

    def _check_ins(self, trigger: str, **stage) -> list[tuple]:
        with (
            recording_sentry() as sent,
            patch("users.housekeeping.prune_expired", return_value={}),
            patch("documents.connectors.active_connectors", **stage),
        ):
            try:
                call_command(
                    "sync_docs", "--all", "--stage=housekeeping", f"--trigger={trigger}"
                )
            except RuntimeError:
                pass
        return [
            (event["monitor_slug"], event["status"])
            for event in sent
            if event.get("type") == "check_in"
        ]

    def test_a_scheduled_run_reports_its_start_and_end(self):
        self.assertEqual(
            self._check_ins("scheduler", return_value=[]),
            [("hourly-sync", "in_progress"), ("hourly-sync", "ok")],
        )

    def test_a_scheduled_run_that_crashes_reports_an_error(self):
        self.assertEqual(
            self._check_ins("scheduler", side_effect=RuntimeError("no database")),
            [("hourly-sync", "in_progress"), ("hourly-sync", "error")],
        )

    def test_a_manual_run_does_not_stand_in_for_the_scheduled_one(self):
        self.assertEqual(self._check_ins("manual", return_value=[]), [])


class UrlTests(TestCase):
    def test_search_text_and_link_tokens_stay_out_of_reports(self):
        token = "tok_5f2c9a7e1d"
        with (
            recording_sentry() as sent,
            patch(
                "documents.views.DocumentIndexView.get",
                side_effect=RuntimeError("search broke"),
            ),
            patch(
                "alerts.views.UnsubscribeView.get",
                side_effect=RuntimeError("unsubscribe broke"),
            ),
        ):
            client = APIClient()
            client.get("/api/documents/?q=my+private+loan+question")
            client.get(f"/api/alerts/unsubscribe/{token}/")

        errors = [event for event in sent if event.get("exception")]
        self.assertEqual(len(errors), 2)
        report = json.dumps(errors)
        self.assertIn("search broke", report)
        self.assertIn("unsubscribe broke", report)
        self.assertNotIn("private", report)
        self.assertNotIn(token, report)


class ScrubTests(SimpleTestCase):
    def test_a_request_url_keeps_its_route_but_not_query_text_or_link_tokens(self):
        event = {
            "request": {
                "url": "https://api.example/api/alerts/unsubscribe/tok_5f2c9a7e1d/",
                "query_string": "q=my+private+loan+question",
                "method": "GET",
            }
        }
        self.assertEqual(
            sentry.scrub(event)["request"],
            {
                "url": "https://api.example/api/alerts/unsubscribe/[Filtered]/",
                "method": "GET",
            },
        )


class ModelFailureTests(SimpleTestCase):
    def test_a_gemini_failure_the_code_catches_sends_nothing(self):
        client = genai.Client(
            api_key="test-key",
            http_options=types.HttpOptions(
                base_url="http://127.0.0.1:9",  # nothing listens; fails at once
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        with recording_sentry() as sent:
            with self.assertRaises(httpx.ConnectError):
                client.models.generate_content(model="gemini-test", contents="hi")
        self.assertEqual(sent, [])
