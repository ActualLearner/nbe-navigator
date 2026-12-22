"""Error reports and traces (D43), sent to Sentry only when SENTRY_DSN is set.

A report says what broke, never what someone sent. Request bodies (sign-in
codes, passwords, refresh tokens, chat questions) and stack-frame local
variables are left out, and IP addresses and cookies are not attached. Sentry's
own scrubber matches exact names such as "password", so it would let
`refresh_token`, `code` or `email` through; dropping bodies and locals
outright doesn't depend on naming. Query strings (search text) and unsubscribe
tokens are cut from URLs too.

Sentry's Google GenAI integration switches itself on when google-genai is
installed and reports every failed Gemini call as an unhandled error, including
the 429s and 503s the provider chain (core.llm) recovers from by moving to the
next model. It stays off: the code that gives up logs the failure itself
(chat views, the ETL passes), and that report arrives once.
"""

from __future__ import annotations

import os
import re

import sentry_sdk
from sentry_sdk.crons import monitor
from sentry_sdk.integrations.google_genai import GoogleGenAIIntegration
from sentry_sdk.utils import get_default_release

TRACES_SAMPLE_RATE = 0.1
# The deploy workflow polls this; tracing it would only spend the quota.
UNTRACED_PATHS = ("/api/health/",)


def _path(context: dict) -> str:
    asgi = context.get("asgi_scope") or {}
    wsgi = context.get("wsgi_environ") or {}
    return asgi.get("path") or wsgi.get("PATH_INFO") or ""


def traces_sampler(context: dict) -> float:
    """Trace 10% of requests and chat answers, never health checks."""
    if _path(context).startswith(UNTRACED_PATHS):
        return 0.0
    parent = context.get("parent_sampled")
    if parent is not None:
        return 1.0 if parent else 0.0
    return TRACES_SAMPLE_RATE


# An unsubscribe link's token is the only secret a URL path carries.
_UNSUBSCRIBE_TOKEN = re.compile(r"(/unsubscribe/)[^/?#]+")


def scrub(event: dict, _hint: dict | None = None) -> dict:
    """Keep the route, drop what was typed: query strings and link tokens."""
    request = event.get("request")
    if isinstance(request, dict):
        request.pop("query_string", None)
        url = request.get("url")
        if isinstance(url, str):
            request["url"] = _UNSUBSCRIBE_TOKEN.sub(r"\1[Filtered]", url)
    return event


def scheduled_sync() -> monitor:
    """Tell Sentry that the hourly sync started and how it ended.

    Sentry emails when two runs in a row fail or never start. Heroku Scheduler
    says nothing about either. The first check-in creates the monitor.
    """
    return monitor(
        monitor_slug="hourly-sync",
        monitor_config={
            "schedule": {"type": "interval", "value": 1, "unit": "hour"},
            "checkin_margin": 30,
            "max_runtime": 180,
            "failure_issue_threshold": 2,
            "recovery_threshold": 1,
        },
    )


def options(dsn: str) -> dict:
    """Arguments for sentry_sdk.init."""
    return {
        "dsn": dsn,
        "environment": os.environ.get("SENTRY_ENVIRONMENT", "production"),
        # The SDK finds SENTRY_RELEASE or a commit (git, HEROKU_SLUG_COMMIT); a
        # container build has neither, so fall back to Heroku's release number
        # (runtime dyno metadata).
        "release": get_default_release() or os.environ.get("HEROKU_RELEASE_VERSION"),
        "traces_sampler": traces_sampler,
        "send_default_pii": False,
        "max_request_body_size": "never",
        "include_local_variables": False,
        "before_send": scrub,
        "before_send_transaction": scrub,
        "disabled_integrations": [GoogleGenAIIntegration()],
    }


def init() -> None:
    dsn = os.environ.get("SENTRY_DSN", "")
    if dsn:
        sentry_sdk.init(**options(dsn))
