"""Per-tier rate limiting on LLM-costing endpoints (D36, #143)."""

from datetime import datetime
from datetime import timezone as dt_timezone

from chat.models import RateLimitCounter
from chat.services.rate_limits import (
    RateLimitExceeded,
    enforce_action_quota,
    enforce_chat_message_quota,
)
from django.test import TransactionTestCase, override_settings
from users.tests import create_test_user as make_user

# Fixed "now" inside a day, for deterministic window assertions.
NOW = datetime(2026, 9, 10, 15, 30, 17, tzinfo=dt_timezone.utc)


@override_settings(
    RATE_LIMITS={"free": {"chat_message": {"per_day": 2, "per_minute": 2}}}
)
class EnforceQuotaServiceTests(TransactionTestCase):
    def setUp(self):
        self.user = make_user()

    def test_first_spend_creates_counter_row(self):
        enforce_chat_message_quota(self.user, now=NOW)

        daily = RateLimitCounter.objects.get(
            user=self.user,
            action="chat_message",
            window_start=NOW.replace(hour=0, minute=0, second=0, microsecond=0),
        )
        self.assertEqual(daily.count, 1)
        minute = RateLimitCounter.objects.get(
            user=self.user,
            action="chat_message",
            window_start=NOW.replace(second=0, microsecond=0),
        )
        self.assertEqual(minute.count, 1)

    def test_midnight_allows_the_configured_number_of_requests(self):
        midnight = NOW.replace(hour=0, minute=0, second=1, microsecond=0)

        enforce_chat_message_quota(self.user, now=midnight)
        enforce_chat_message_quota(self.user, now=midnight)

        counters = RateLimitCounter.objects.filter(user=self.user)
        self.assertEqual(counters.count(), 2)
        self.assertEqual(sorted(counters.values_list("count", flat=True)), [2, 2])
        with self.assertRaises(RateLimitExceeded) as ctx:
            enforce_chat_message_quota(self.user, now=midnight)
        self.assertEqual(ctx.exception.kind, "per_day")

    @override_settings(
        RATE_LIMITS={"free": {"chat_message": {"per_day": 3, "per_minute": 1}}}
    )
    def test_midnight_burst_refunds_only_daily_and_next_minute_resets(self):
        midnight = NOW.replace(hour=0, minute=0, second=1, microsecond=0)
        enforce_chat_message_quota(self.user, now=midnight)

        with self.assertRaises(RateLimitExceeded) as ctx:
            enforce_chat_message_quota(self.user, now=midnight)
        self.assertEqual(ctx.exception.kind, "per_minute")
        self.assertEqual(ctx.exception.reset_at, midnight.replace(minute=1, second=0))
        self.assertEqual(
            sorted(
                RateLimitCounter.objects.filter(user=self.user).values_list(
                    "count", flat=True
                )
            ),
            [1, 1],
        )

        enforce_chat_message_quota(self.user, now=midnight.replace(minute=1))
        self.assertEqual(
            sorted(
                RateLimitCounter.objects.filter(user=self.user).values_list(
                    "count", flat=True
                )
            ),
            [1, 1, 2],
        )

    @override_settings(
        RATE_LIMITS={"free": {"chat_message": {"per_day": 2, "per_minute": 2}}}
    )
    def test_daily_limit_reached_raises_with_reset_at(self):
        enforce_chat_message_quota(self.user, now=NOW)
        enforce_chat_message_quota(self.user, now=NOW)

        with self.assertRaises(RateLimitExceeded) as ctx:
            enforce_chat_message_quota(self.user, now=NOW)

        self.assertEqual(ctx.exception.kind, "per_day")
        self.assertEqual(ctx.exception.limit, 2)
        self.assertEqual(
            ctx.exception.reset_at,
            datetime(2026, 9, 11, 0, 0, tzinfo=dt_timezone.utc),
        )

    @override_settings(
        RATE_LIMITS={"free": {"chat_message": {"per_day": 2, "per_minute": 2}}}
    )
    def test_day_rollover_resets_the_allowance(self):
        next_day = datetime(2026, 9, 11, 0, 0, 1, tzinfo=dt_timezone.utc)
        enforce_chat_message_quota(self.user, now=NOW)
        enforce_chat_message_quota(self.user, now=NOW)

        # New day — a fresh window, no exception.
        enforce_chat_message_quota(self.user, now=next_day)
        self.assertTrue(
            RateLimitCounter.objects.filter(
                user=self.user,
                window_start=next_day.replace(
                    hour=0, minute=0, second=0, microsecond=0
                ),
            ).exists()
        )

    def test_burst_failure_refunds_the_daily_spend(self):
        # Minute window already exhausted before this request.
        RateLimitCounter.objects.create(
            user=self.user,
            action="chat_message",
            window_kind="per_minute",
            window_start=NOW.replace(second=0, microsecond=0),
            count=1,
        )

        with override_settings(
            RATE_LIMITS={"free": {"chat_message": {"per_day": 2, "per_minute": 1}}}
        ):
            with self.assertRaises(RateLimitExceeded) as ctx:
                enforce_chat_message_quota(self.user, now=NOW)

        self.assertEqual(ctx.exception.kind, "per_minute")
        # The daily spend was refunded — the blocked request costs nothing.
        daily = RateLimitCounter.objects.get(
            user=self.user,
            action="chat_message",
            window_start=NOW.replace(hour=0, minute=0, second=0, microsecond=0),
        )
        self.assertEqual(daily.count, 0)

    def test_unknown_action_is_unlimited(self):
        # An action absent from the tier's mapping is not rate-limited.
        for _ in range(10):
            enforce_action_quota(self.user, "unknown_action", now=NOW)

    @override_settings(
        RATE_LIMITS={"free": {"chat_message": {"per_day": 2, "per_minute": 6}}}
    )
    def test_unknown_tier_fails_closed_to_free_limits(self):
        user = make_user(tier="enterprise")
        with self.assertRaises(RateLimitExceeded):
            for _ in range(3):
                enforce_chat_message_quota(user, now=NOW)


class _EndpointTestBase(TransactionTestCase):
    """Shared scaffolding: an authenticated user asking through a mocked bot."""

    def setUp(self):
        from chat.models import ChatSession
        from rest_framework.test import APIClient

        self.user = make_user(email=f"{type(self).__name__}@example.com")
        self.session = ChatSession.objects.create(user=self.user, name="RL")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _mock_bot(self):
        from contextlib import contextmanager
        from unittest.mock import AsyncMock, patch

        from chat.services.rag_chain import AnswerResult

        @contextmanager
        def _patched():
            with patch("chat.views.RagChatBot.create") as mock_create:
                mock_bot = AsyncMock()

                async def mock_stream(
                    content,
                    history,
                    explicit_document_ids=(),
                    fallback_document_ids=(),
                ):
                    yield {
                        "done": True,
                        "result": AnswerResult(
                            answer="ok",
                            source_urls=[],
                            came_from_structured_facts=False,
                        ),
                        "session_name": None,
                        "documents": [],
                    }

                mock_bot.stream_answer = mock_stream
                mock_create.return_value = mock_bot
                yield

        return _patched()

    def _ask(self):
        import asgiref

        response = self.client.post(
            f"/api/sessions/{self.session.id}/messages/ask/",
            {"content": "hello"},
            content_type="application/json",
        )
        if response.status_code < 300 and response.streaming:

            async def _collect(resp):
                return b"".join([chunk async for chunk in resp.streaming_content])

            asgiref.sync.async_to_sync(_collect)(response)
        return response


class EndpointRateLimitTests(_EndpointTestBase):
    @override_settings(
        RATE_LIMITS={"free": {"chat_message": {"per_day": 1, "per_minute": 10}}}
    )
    def test_daily_limit_returns_429_with_reset_time(self):
        with self._mock_bot():
            self.assertIn(self._ask().status_code, (200, 201))

        blocked = self._ask()
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(blocked.json()["code"], "rate_limited_daily")
        self.assertIn("00:00 UTC", blocked.json()["user_message"])
        self.assertIn("reset_at", blocked.json())

    @override_settings(
        RATE_LIMITS={"free": {"chat_message": {"per_day": 10, "per_minute": 1}}}
    )
    def test_burst_limit_returns_429(self):
        with self._mock_bot():
            self.assertIn(self._ask().status_code, (200, 201))

        blocked = self._ask()
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(blocked.json()["code"], "rate_limited_burst")

    @override_settings(
        RATE_LIMITS={"free": {"chat_message": {"per_day": 1, "per_minute": 1}}}
    )
    def test_browsing_is_never_rate_limited(self):
        from documents.views import DocumentIndexView
        from rest_framework.test import APIRequestFactory

        # Max out every counter for this user...
        enforce_chat_message_quota(self.user, now=NOW)
        with self.assertRaises(RateLimitExceeded):
            enforce_chat_message_quota(self.user, now=NOW)

        # ...the document index still answers.
        request = APIRequestFactory().get("/api/documents/")
        response = DocumentIndexView.as_view()(request)
        self.assertEqual(response.status_code, 200)

    @override_settings(RATE_LIMITS={})
    def test_no_limits_configured_means_unlimited(self):
        with self._mock_bot():
            for _ in range(3):
                self.assertIn(self._ask().status_code, (200, 201))


class GuestQuotaInterplayTests(_EndpointTestBase):
    """Guests keep the #133 lifetime quota; the burst window stacks on top."""

    @override_settings(
        RATE_LIMITS={"free": {"chat_message": {"per_day": 100, "per_minute": 1}}}
    )
    def test_guest_burst_cap_applies(self):
        with self._mock_bot():
            self.assertIn(self._ask().status_code, (200, 201))

        blocked = self._ask()
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(blocked.json()["code"], "rate_limited_burst")
