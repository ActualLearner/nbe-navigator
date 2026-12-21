from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from chat.models import ChatSession, RateLimitCounter
from users import tokens
from users.housekeeping import prune_expired
from users.models import EmailCode, RefreshToken, User
from users.tests import create_test_user


def _age(queryset, **fields):
    queryset.update(**fields)


class PruneExpiredTests(TestCase):
    def setUp(self):
        self.now = timezone.now()

    def test_old_counters_go_and_recent_ones_stay(self):
        user = create_test_user("a@example.com")
        for days in (0, 1, 3):
            RateLimitCounter.objects.create(
                user=user,
                action="chat_message",
                window_kind="per_day",
                window_start=self.now - timedelta(days=days),
                count=1,
            )
        self.assertEqual(prune_expired(self.now)["rate_counters"], 1)
        self.assertEqual(RateLimitCounter.objects.count(), 2)

    def test_day_old_codes_go(self):
        fresh = EmailCode.objects.create(
            email="a@example.com",
            purpose="sign_in",
            code_hash="x",
            expires_at=self.now,
        )
        old = EmailCode.objects.create(
            email="b@example.com",
            purpose="sign_in",
            code_hash="y",
            expires_at=self.now,
        )
        _age(
            EmailCode.objects.filter(pk=old.pk), created_at=self.now - timedelta(days=2)
        )
        prune_expired(self.now)
        self.assertEqual(
            list(EmailCode.objects.values_list("pk", flat=True)), [fresh.pk]
        )

    def test_dead_refresh_tokens_go_and_live_ones_stay(self):
        user = create_test_user("a@example.com")
        live = tokens.start_session(user)
        for _ in range(3):
            tokens.start_session(user)
        expired, revoked, rotated = RefreshToken.objects.exclude(
            family=tokens.family_of(live.refresh_token)
        )
        _age(
            RefreshToken.objects.filter(pk=expired.pk),
            expires_at=self.now - timedelta(seconds=1),
        )
        _age(
            RefreshToken.objects.filter(pk=revoked.pk),
            revoked_at=self.now - timedelta(days=2),
        )
        _age(
            RefreshToken.objects.filter(pk=rotated.pk),
            used_at=self.now - timedelta(days=8),
        )
        self.assertEqual(prune_expired(self.now)["refresh_tokens"], 3)
        tokens.rotate(live.refresh_token)  # still works

    def test_abandoned_guests_and_their_chats_go(self):
        abandoned = create_test_user(anonymous=True)
        ChatSession.objects.create(user=abandoned)
        recent = create_test_user(anonymous=True)
        resumable = create_test_user(anonymous=True)
        tokens.start_session(resumable)
        account = create_test_user("idle@example.com")
        long_ago = self.now - timedelta(days=90)
        _age(
            User.objects.filter(pk__in=[abandoned.pk, resumable.pk, account.pk]),
            last_seen_at=long_ago,
        )

        self.assertEqual(prune_expired(self.now)["guests"], 1)
        self.assertFalse(User.objects.filter(pk=abandoned.pk).exists())
        self.assertFalse(ChatSession.objects.filter(user_id=abandoned.pk).exists())
        remaining = set(User.objects.values_list("pk", flat=True))
        self.assertEqual(remaining, {recent.pk, resumable.pk, account.pk})
