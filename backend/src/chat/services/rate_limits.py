"""Per-tier rate limiting for LLM-costing endpoints (D36, #143).

Fixed UTC windows with DB-backed counters (no Redis exists in this stack,
D38). A spend is an atomic conditional ``UPDATE ... WHERE count < limit``:
concurrent requests can never overshoot the limit — the race loser simply
gets a 429. Limits come from ``settings.RATE_LIMITS`` keyed by the user's
tier (unknown tiers fail closed to ``free``); an action missing from a
tier's mapping is unlimited. Browsing/index/search are never counted.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

from chat.models import RateLimitCounter
from django.conf import settings
from django.db.models import F
from django.utils import timezone

logger = logging.getLogger(__name__)

CHAT_MESSAGE_ACTION = "chat_message"


@dataclass(frozen=True)
class RateLimitExceeded(Exception):
    """Raised when a spend would exceed the tier's configured limit."""

    kind: str  # "per_day" | "per_minute"
    action: str
    limit: int
    reset_at: datetime

    def __str__(self) -> str:  # pragma: no cover - logging convenience
        reset = f"{self.reset_at:%Y-%m-%d %H:%M} UTC"
        return (
            f"{self.action} exceeded {self.kind} limit ({self.limit}); resets {reset}"
        )


def _window_start(now: datetime, kind: str) -> datetime:
    """Start of the fixed UTC window containing ``now``."""
    now = now.astimezone(dt_timezone.utc)
    if kind == "per_day":
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    if kind == "per_minute":
        return now.replace(second=0, microsecond=0)
    raise ValueError(f"Unknown rate-limit window kind: {kind}")


def _window_end(start: datetime, kind: str) -> datetime:
    if kind == "per_day":
        return start + timedelta(days=1)
    if kind == "per_minute":
        return start + timedelta(minutes=1)
    raise ValueError(f"Unknown rate-limit window kind: {kind}")


def _limits_for(user, action: str) -> dict[str, int | None]:
    """The configured limits for ``user``'s tier; unknown tiers fail closed."""
    tiers = getattr(settings, "RATE_LIMITS", {}) or {}
    tier = getattr(user, "tier", None) or "free"
    actions = tiers.get(tier) or tiers.get("free") or {}
    limits = actions.get(action) or {}
    return {
        "per_day": limits.get("per_day"),
        "per_minute": limits.get("per_minute"),
    }


def _spend(user, action: str, kind: str, limit: int, now: datetime) -> None:
    """Atomically spend one unit; raise when the window's limit is reached."""
    # Precondition (DBC): a configured limit of zero or less is a settings
    # bug — fail loudly at the seam instead of silently rejecting everyone.
    assert limit >= 1, f"{action}.{kind} limit must be >= 1, got {limit}"
    start = _window_start(now, kind)
    RateLimitCounter.objects.get_or_create(
        user=user,
        action=action,
        window_kind=kind,
        window_start=start,
        defaults={"count": 0},
    )
    updated = RateLimitCounter.objects.filter(
        user=user,
        action=action,
        window_kind=kind,
        window_start=start,
        count__lt=limit,
    ).update(count=F("count") + 1)
    if not updated:
        raise RateLimitExceeded(
            kind=kind, action=action, limit=limit, reset_at=_window_end(start, kind)
        )


def _refund(user, action: str, kind: str, now: datetime) -> None:
    """Undo a spend (best-effort) when a later window's check fails."""
    start = _window_start(now, kind)
    RateLimitCounter.objects.filter(
        user=user,
        action=action,
        window_kind=kind,
        window_start=start,
        count__gt=0,
    ).update(count=F("count") - 1)


def enforce_action_quota(user, action: str, *, now: datetime | None = None) -> None:
    """Spend one unit of ``action`` for ``user``; raise when over limit.

    The per-day window is spent first; if the per-minute burst check then
    fails, the daily spend is refunded so a blocked request never consumes
    daily allowance (small race: a concurrent refund may free one extra
    slot — bounded, not exploitable).
    """
    now = now or timezone.now()
    limits = _limits_for(user, action)
    if not any(limits.values()):
        return
    if limits["per_day"] is not None:
        _spend(user, action, "per_day", limits["per_day"], now)
    if limits["per_minute"] is not None:
        try:
            _spend(user, action, "per_minute", limits["per_minute"], now)
        except RateLimitExceeded:
            if limits["per_day"] is not None:
                _refund(user, action, "per_day", now)
            raise


def enforce_chat_message_quota(user, *, now: datetime | None = None) -> None:
    """Spend one chat message against the user's tier (D36)."""
    enforce_action_quota(user, CHAT_MESSAGE_ACTION, now=now)
