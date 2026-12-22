"""Answer allowances for chat (D36, revised Dec 2026).

Guests get ``ANSWER_LIMITS["guest"]`` and accounts ``ANSWER_LIMITS["account"]``,
each a daily and a per-minute window. Guests are also capped per client
network (``ANSWER_LIMITS["guest_ip"]``), because anyone can start a fresh guest
identity. Accounts never are: people behind a shared address (an office, a
mobile carrier's NAT) can always sign in and keep going.

Counters live in the database in fixed UTC windows (there is no Redis, D38).
A spend is an atomic conditional ``UPDATE ... WHERE count < limit``, so
concurrent requests can never overshoot; the loser of a race gets a 429.
An answer that fails on our side is refunded. Browsing, the document index
and search are never counted.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.db.models import F
from django.utils import timezone

from chat.models import RateLimitCounter

logger = logging.getLogger(__name__)

ANSWER = "chat_message"
WINDOW_KINDS = ("per_day", "per_minute")


@dataclass(frozen=True)
class RateLimitExceeded(Exception):
    """A spend would pass a configured limit."""

    scope: str  # "guest" | "account" | "guest_ip"
    kind: str  # "per_day" | "per_minute"
    limit: int
    reset_at: datetime

    def __str__(self) -> str:  # pragma: no cover - logging convenience
        return (
            f"{self.scope} {self.kind} limit ({self.limit}) reached; "
            f"resets {self.reset_at:%Y-%m-%d %H:%M} UTC"
        )


@dataclass(frozen=True)
class Allowance:
    """Today's answers for one user, for display."""

    limit: int
    remaining: int
    resets_at: datetime

    def as_dict(self) -> dict:
        return {
            "limit": self.limit,
            "remaining": self.remaining,
            "resets_at": self.resets_at.isoformat(),
        }


def client_key(ip: str | None) -> str:
    """A pseudonymous key for the client's network, or "" when unknown.

    Only an HMAC of the address is stored. IPv6 counts by its /64, the
    prefix one subscriber controls, so rotating addresses inside it gains
    nothing.
    """
    try:
        address = ipaddress.ip_address((ip or "").strip())
    except ValueError:
        return ""
    client = str(address)
    if isinstance(address, ipaddress.IPv6Address):
        client = str(
            address.ipv4_mapped or ipaddress.ip_network(f"{address}/64", strict=False)
        )
    return hmac.new(
        settings.SECRET_KEY.encode(), f"client:{client}".encode(), hashlib.sha256
    ).hexdigest()[:32]


def _window_start(now: datetime, kind: str) -> datetime:
    now = now.astimezone(UTC)
    if kind == "per_day":
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    if kind == "per_minute":
        return now.replace(second=0, microsecond=0)
    raise ValueError(f"Unknown rate-limit window kind: {kind}")


def _window_end(start: datetime, kind: str) -> datetime:
    return start + (timedelta(days=1) if kind == "per_day" else timedelta(minutes=1))


def _limits() -> dict:
    return getattr(settings, "ANSWER_LIMITS", None) or {}


def _plan(user, client: str) -> list[tuple[str, dict, dict]]:
    """(scope, counter owner, windows) for every allowance a spend draws on."""
    limits = _limits()
    scope = "guest" if user.is_guest else "account"
    plan = [(scope, {"user": user}, limits.get(scope) or {})]
    if user.is_guest and client:
        plan.append(
            (
                "guest_ip",
                {"user": None, "client_key": client},
                limits.get("guest_ip") or {},
            )
        )
    return plan


def _spend(scope: str, owner: dict, kind: str, limit: int, now: datetime) -> None:
    # A limit below 1 is a settings bug; fail loudly instead of blocking everyone.
    assert limit >= 1, f"{scope}.{kind} limit must be >= 1, got {limit}"
    start = _window_start(now, kind)
    window = dict(owner, action=ANSWER, window_kind=kind, window_start=start)
    RateLimitCounter.objects.get_or_create(**window, defaults={"count": 0})
    spent = RateLimitCounter.objects.filter(**window, count__lt=limit).update(
        count=F("count") + 1
    )
    if not spent:
        raise RateLimitExceeded(
            scope=scope, kind=kind, limit=limit, reset_at=_window_end(start, kind)
        )


def _refund(owner: dict, kind: str, at: datetime) -> None:
    RateLimitCounter.objects.filter(
        **owner,
        action=ANSWER,
        window_kind=kind,
        window_start=_window_start(at, kind),
        count__gt=0,
    ).update(count=F("count") - 1)


def spend_answer(user, *, client: str = "", now: datetime | None = None) -> None:
    """Spend one answer from every allowance ``user`` draws on, or raise.

    All or nothing: when a later window is full, the earlier spends are
    refunded, so a blocked request never uses up allowance.
    """
    now = now or timezone.now()
    spent: list[tuple[dict, str]] = []
    try:
        for scope, owner, windows in _plan(user, client):
            for kind in WINDOW_KINDS:
                limit = windows.get(kind)
                if limit is None:
                    continue
                _spend(scope, owner, kind, limit, now)
                spent.append((owner, kind))
    except RateLimitExceeded:
        for owner, kind in spent:
            _refund(owner, kind, now)
        raise


def refund_answer(user, *, client: str = "", spent_at: datetime) -> None:
    """Give back an answer that failed on our side (best effort)."""
    try:
        for _, owner, windows in _plan(user, client):
            for kind in WINDOW_KINDS:
                if windows.get(kind) is not None:
                    _refund(owner, kind, spent_at)
    except Exception:
        logger.exception("Refunding a failed answer for user %s failed", user.pk)


def daily_allowance(user, *, now: datetime | None = None) -> Allowance | None:
    """Today's answers for ``user``, or None when unlimited."""
    now = now or timezone.now()
    scope = "guest" if user.is_guest else "account"
    limit = (_limits().get(scope) or {}).get("per_day")
    if limit is None:
        return None
    start = _window_start(now, "per_day")
    used = (
        RateLimitCounter.objects.filter(
            user=user, action=ANSWER, window_kind="per_day", window_start=start
        )
        .values_list("count", flat=True)
        .first()
        or 0
    )
    return Allowance(
        limit=limit,
        remaining=max(limit - used, 0),
        resets_at=_window_end(start, "per_day"),
    )
