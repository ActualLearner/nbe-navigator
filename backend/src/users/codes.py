"""Emailed 6-digit codes: proof that someone controls an address right now."""

from __future__ import annotations

import hmac
import secrets
from datetime import timedelta

from django.db.models import F
from django.utils import timezone

from users.models import EmailCode, User, normalize_email

CODE_TTL = timedelta(minutes=10)
MAX_ATTEMPTS = 5
MAX_SENDS_PER_HOUR = 5


class CodeError(Exception):
    """The code is wrong, expired, used up, or was never sent."""


class TooManyCodes(Exception):
    """This address was sent too many codes in the last hour."""


def send_code(
    email: str, purpose: EmailCode.Purpose, *, user: User | None = None
) -> None:
    """Email a fresh code, replacing any earlier unused code for the purpose."""
    from users.emails import send_code_email

    email = normalize_email(email)
    now = timezone.now()
    recent = EmailCode.objects.filter(
        email=email, created_at__gte=now - timedelta(hours=1)
    ).count()
    if recent >= MAX_SENDS_PER_HOUR:
        raise TooManyCodes(email)
    code = f"{secrets.randbelow(1_000_000):06d}"
    EmailCode.objects.filter(
        email=email, purpose=purpose, consumed_at__isnull=True
    ).update(consumed_at=now)
    EmailCode.objects.create(
        email=email,
        purpose=purpose,
        user=user,
        code_hash=EmailCode.hash(code),
        expires_at=now + CODE_TTL,
    )
    send_code_email(email, code, purpose)


def consume_code(
    email: str, purpose: EmailCode.Purpose, code: str, *, user: User | None = None
) -> EmailCode:
    """Check ``code`` and mark it used; every wrong guess spends an attempt."""
    email = normalize_email(email)
    now = timezone.now()
    rows = EmailCode.objects.filter(
        email=email, purpose=purpose, consumed_at__isnull=True, expires_at__gt=now
    )
    if user is not None:
        rows = rows.filter(user=user)
    row = rows.order_by("-created_at").first()
    if row is None:
        raise CodeError("That code has expired. Request a new one.")
    spent = EmailCode.objects.filter(pk=row.pk, attempts__lt=MAX_ATTEMPTS).update(
        attempts=F("attempts") + 1
    )
    if not spent:
        raise CodeError("Too many attempts. Request a new code.")
    candidate = "".join(ch for ch in str(code or "") if ch.isdigit())
    if not hmac.compare_digest(row.code_hash, EmailCode.hash(candidate)):
        raise CodeError("That code is incorrect.")
    used = EmailCode.objects.filter(pk=row.pk, consumed_at__isnull=True).update(
        consumed_at=now
    )
    if not used:
        raise CodeError("That code was already used. Request a new one.")
    return row
