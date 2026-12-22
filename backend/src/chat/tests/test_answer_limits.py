"""Answer allowances: guests 10/day plus a network cap, accounts 50/day (D36)."""

import json
from contextlib import contextmanager
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from chat.models import ChatMessage, ChatSession, RateLimitCounter
from chat.services.rag_chain import AnswerResult
from chat.services.rate_limits import (
    RateLimitExceeded,
    client_key,
    daily_allowance,
    refund_answer,
    spend_answer,
)
from users.tests import create_test_user

NOW = datetime(2026, 9, 10, 15, 30, 17, tzinfo=UTC)
MIDNIGHT = datetime(2026, 9, 11, tzinfo=UTC)

LIMITS = {
    "guest": {"per_day": 3, "per_minute": 10},
    "account": {"per_day": 5, "per_minute": 10},
    "guest_ip": {"per_day": 4},
}


def guest():
    return create_test_user(anonymous=True)


@override_settings(ANSWER_LIMITS=LIMITS)
class SpendTests(TestCase):
    def test_a_spend_counts_in_the_day_and_the_minute(self):
        user = create_test_user("a@example.com")
        spend_answer(user, now=NOW)
        windows = dict(
            RateLimitCounter.objects.filter(user=user).values_list(
                "window_kind", "count"
            )
        )
        self.assertEqual(windows, {"per_day": 1, "per_minute": 1})

    def test_a_full_day_blocks_until_midnight_utc(self):
        user = guest()
        for _ in range(3):
            spend_answer(user, now=NOW)
        with self.assertRaises(RateLimitExceeded) as ctx:
            spend_answer(user, now=NOW)
        self.assertEqual(
            (ctx.exception.scope, ctx.exception.kind), ("guest", "per_day")
        )
        self.assertEqual(ctx.exception.reset_at, MIDNIGHT)
        spend_answer(user, now=MIDNIGHT)  # a new day

    @override_settings(
        ANSWER_LIMITS={"account": {"per_day": 5, "per_minute": 1}},
    )
    def test_a_burst_block_does_not_use_up_the_day(self):
        user = create_test_user("a@example.com")
        spend_answer(user, now=NOW)
        with self.assertRaises(RateLimitExceeded) as ctx:
            spend_answer(user, now=NOW)
        self.assertEqual(ctx.exception.kind, "per_minute")
        self.assertEqual(daily_allowance(user, now=NOW).remaining, 4)

    def test_new_guest_identities_share_their_network_cap(self):
        network = client_key("198.51.100.7")
        for _ in range(2):
            fresh = guest()
            spend_answer(fresh, client=network, now=NOW)
            spend_answer(fresh, client=network, now=NOW)
        late = guest()
        with self.assertRaises(RateLimitExceeded) as ctx:
            spend_answer(late, client=network, now=NOW)
        self.assertEqual(ctx.exception.scope, "guest_ip")
        # The blocked request cost the new guest nothing.
        self.assertEqual(daily_allowance(late, now=NOW).remaining, 3)
        # Another network is unaffected.
        spend_answer(late, client=client_key("203.0.113.9"), now=NOW)

    def test_accounts_are_never_network_capped(self):
        network = client_key("198.51.100.7")
        for n in range(6):
            user = create_test_user(f"u{n}@example.com")
            spend_answer(user, client=network, now=NOW)
        self.assertFalse(RateLimitCounter.objects.filter(user=None).exists())

    def test_a_refund_returns_the_answer_to_the_day_it_came_from(self):
        user = guest()
        before_midnight = MIDNIGHT.replace(day=10, hour=23, minute=59)
        spend_answer(user, now=before_midnight)
        spend_answer(user, now=MIDNIGHT)
        refund_answer(user, spent_at=before_midnight)
        self.assertEqual(daily_allowance(user, now=before_midnight).remaining, 3)
        self.assertEqual(daily_allowance(user, now=MIDNIGHT).remaining, 2)

    def test_no_limits_configured_means_unlimited(self):
        with override_settings(ANSWER_LIMITS={}):
            user = guest()
            for _ in range(20):
                spend_answer(user, client=client_key("198.51.100.7"), now=NOW)
            self.assertIsNone(daily_allowance(user))


@override_settings(SECRET_KEY="test-secret")
class ClientKeyTests(TestCase):
    def test_keys_are_pseudonymous_and_stable(self):
        key = client_key("198.51.100.7")
        self.assertEqual(len(key), 32)
        self.assertNotIn("198", key)
        self.assertEqual(key, client_key(" 198.51.100.7 "))
        self.assertNotEqual(key, client_key("198.51.100.8"))

    def test_ipv6_counts_by_subscriber_prefix(self):
        self.assertEqual(
            client_key("2001:db8:1:2::1"), client_key("2001:db8:1:2:ffff::9")
        )
        self.assertNotEqual(
            client_key("2001:db8:1:2::1"), client_key("2001:db8:1:3::1")
        )
        self.assertEqual(client_key("::ffff:198.51.100.7"), client_key("198.51.100.7"))

    def test_unknown_addresses_have_no_key(self):
        self.assertEqual(client_key(None), "")
        self.assertEqual(client_key("not-an-ip"), "")


@override_settings(ANSWER_LIMITS=LIMITS)
class AskEndpointTests(TransactionTestCase):
    def setUp(self):
        # Limits count per clock minute and day; a test must not cross into the next.
        clock = patch("django.utils.timezone.now", return_value=timezone.now())
        clock.start()
        self.addCleanup(clock.stop)
        self.client = APIClient()
        self.sign_in(guest())

    def sign_in(self, user):
        self.user = user
        self.session = ChatSession.objects.create(user=user)
        self.client.force_authenticate(user=user)

    @contextmanager
    def bot(self, *, fails=False, setup_fails=False, small_talk=False):
        with patch("chat.views.RagChatBot.create") as create:
            if setup_fails:
                create.side_effect = RuntimeError("vector store down")
            bot = AsyncMock()

            async def stream(content, history, **kwargs):
                if fails:
                    raise RuntimeError("every provider failed")
                yield {
                    "done": True,
                    "result": AnswerResult(
                        answer="An answer.",
                        source_urls=[],
                        came_from_structured_facts=False,
                    ),
                    "session_name": None,
                    "documents": [],
                    "small_talk": small_talk,
                }

            bot.stream_answer = stream
            create.return_value = bot
            yield

    def ask(
        self,
        ip="198.51.100.7",
        fails=False,
        setup_fails=False,
        small_talk=False,
        **headers,
    ):
        """POST a question; returns (response, the stream's events)."""
        with self.bot(fails=fails, setup_fails=setup_fails, small_talk=small_talk):
            response = self.client.post(
                f"/api/sessions/{self.session.id}/messages/ask/",
                {"content": "What is the reserve requirement?"},
                format="json",
                REMOTE_ADDR=ip,
                **headers,
            )
            events = []
            if response.streaming:

                async def collect():
                    return b"".join([c async for c in response.streaming_content])

                body = async_to_sync(collect)().decode()
                events = [
                    json.loads(line[len("data: ") :])
                    for line in body.splitlines()
                    if line.startswith("data: ")
                ]
        return response, events

    def test_each_reply_reports_the_answers_left_today(self):
        _, events = self.ask()
        done = next(e for e in events if e.get("done"))
        self.assertEqual(done["answers"]["limit"], 3)
        self.assertEqual(done["answers"]["remaining"], 2)

    def test_a_greeting_costs_no_answer(self):
        _, events = self.ask(small_talk=True)
        self.assertEqual(events[-1]["answers"]["remaining"], 3)

    def test_a_guest_out_of_answers_is_offered_sign_in(self):
        for _ in range(3):
            self.ask()
        human_turns = ChatMessage.objects.filter(role=ChatMessage.Role.HUMAN).count()
        blocked, _ = self.ask()
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(blocked.data["code"], "guest_quota_exhausted")
        self.assertEqual(
            blocked.data["user_message"],
            "You've used today's 3 free answers. Sign in for 5 a day; "
            "your chats come with you.",
        )
        self.assertIn("reset_at", blocked.data)
        # Blocked before any work: the turn was not saved.
        self.assertEqual(
            ChatMessage.objects.filter(role=ChatMessage.Role.HUMAN).count(),
            human_turns,
        )

    def test_a_network_out_of_guest_answers_is_offered_sign_in(self):
        for _ in range(2):
            self.ask()
            self.ask()
            self.sign_in(guest())
        blocked, _ = self.ask()
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(blocked.data["code"], "guest_quota_exhausted")
        self.assertIn("from your network", blocked.data["user_message"])

    def test_on_heroku_the_router_appended_address_is_counted(self):
        from django.conf import settings

        proxied = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
        with override_settings(REST_FRAMEWORK=proxied):
            for spoofed in ("1.1.1.1", "2.2.2.2"):
                self.sign_in(guest())
                self.ask(HTTP_X_FORWARDED_FOR=f"{spoofed}, 198.51.100.7")
        counted = RateLimitCounter.objects.get(user=None)
        self.assertEqual(counted.client_key, client_key("198.51.100.7"))
        self.assertEqual(counted.count, 2)

    def test_an_account_out_of_answers_is_told_when_more_arrive(self):
        self.sign_in(create_test_user("a@example.com"))
        for _ in range(5):
            self.ask()
        blocked, _ = self.ask()
        self.assertEqual(blocked.data["code"], "rate_limited_daily")
        self.assertRegex(
            blocked.data["user_message"],
            r"^You've used today's 5 answers\. More in about \d+ (hours|minutes?)\.$",
        )

    @override_settings(ANSWER_LIMITS={"guest": {"per_day": 10, "per_minute": 1}})
    def test_bursts_are_slowed_down(self):
        self.ask()
        blocked, _ = self.ask()
        self.assertEqual(blocked.data["code"], "rate_limited_burst")

    def test_a_failed_answer_is_refunded(self):
        _, events = self.ask(fails=True)
        self.assertEqual(events[-1]["error"], "RAG chain failed.")
        self.assertEqual(daily_allowance(self.user).remaining, 3)
        self.assertEqual(RateLimitCounter.objects.get(user=None).count, 0)

    def test_asking_again_after_a_failure_does_not_repeat_the_question(self):
        self.ask(fails=True)
        self.ask()
        self.assertEqual(
            list(self.session.messages.order_by("id").values_list("role", flat=True)),
            ["human", "ai"],
        )
        # Answered since: the same words are a new question.
        self.ask()
        self.assertEqual(self.session.messages.count(), 4)

    def test_a_failed_setup_is_refunded(self):
        response, _ = self.ask(setup_fails=True)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(daily_allowance(self.user).remaining, 3)

    def test_deleting_chats_does_not_restore_answers(self):
        for _ in range(3):
            self.ask()
        self.session.delete()
        self.session = ChatSession.objects.create(user=self.user)
        blocked, _ = self.ask()
        self.assertEqual(blocked.status_code, 429)

    def test_the_account_page_shows_the_allowance(self):
        self.ask()
        data = self.client.get("/api/account/").json()
        self.assertEqual(data["answers"]["limit"], 3)
        self.assertEqual(data["answers"]["remaining"], 2)
        self.assertNotIn("tier", data)

    def test_browsing_is_never_counted(self):
        for _ in range(3):
            self.ask()
        self.assertEqual(self.client.get("/api/documents/").status_code, 200)
