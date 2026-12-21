"""Delete rows that can no longer matter. Run hourly by ``sync_docs --all``.

Every answer adds rate-limit counters and every refresh a token row, and
each new browser starts a guest; without pruning, these grow forever.
"""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

# A rotated refresh token is kept a week so reusing a stolen one still
# revokes its family; after that, reuse just fails as an unknown token.
USED_TOKEN_DAYS = 7


def prune_expired(now=None) -> dict[str, int]:
    """Delete stale counters, codes, tokens and abandoned guests; return counts."""
    from chat.models import RateLimitCounter
    from users.models import EmailCode, RefreshToken, User

    now = now or timezone.now()
    day = timedelta(days=1)
    deleted = {}

    # Windows start at most a day before they end; two days keeps today's
    # and yesterday's for anyone looking at recent usage.
    deleted["rate_counters"] = RateLimitCounter.objects.filter(
        window_start__lt=now - 2 * day
    ).delete()[0]
    # Codes live 10 minutes; the 5-per-hour send cap only looks back an hour.
    deleted["email_codes"] = EmailCode.objects.filter(
        created_at__lt=now - day
    ).delete()[0]
    deleted["refresh_tokens"] = RefreshToken.objects.filter(
        Q(expires_at__lt=now)
        | Q(revoked_at__lt=now - day)
        | Q(used_at__lt=now - timedelta(days=USED_TOKEN_DAYS))
    ).delete()[0]
    # A guest idle past the refresh lifetime can never resume their session,
    # so their chats are unreachable. Deleting cascades to them.
    live = RefreshToken.objects.filter(
        expires_at__gt=now, revoked_at__isnull=True
    ).values("user_id")
    idle_since = now - timedelta(days=settings.AUTH_REFRESH_TOKEN_DAYS + 1)
    deleted["guests"] = (
        User.objects.filter(is_guest=True, last_seen_at__lt=idle_since)
        .exclude(pk__in=live)
        .delete()[1]
        .get("users.User", 0)
    )
    return deleted
