"""Session tokens issued by this backend.

- Access token: a short-lived HS256 JWT sent as ``Authorization: Bearer``.
  Stateless, so authenticating a request is one signature check plus one
  primary-key lookup.
- Refresh token: an opaque random string, stored only as a SHA-256 hash, and
  rotated on every use (``RefreshToken``). Reusing a rotated token revokes
  its whole family, which ends a stolen session at the owner's next refresh.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta

import jwt
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from users.models import RefreshToken, User

ISSUER = "birr-ai"
AUDIENCE = "birr-ai-api"
ALGORITHM = "HS256"


class InvalidToken(Exception):
    """The token is malformed, expired, revoked or reused."""


def _signing_key() -> str:
    configured = getattr(settings, "AUTH_SIGNING_KEY", "")
    if configured:
        return configured
    # Derived, not SECRET_KEY itself, so a leaked token-signing key cannot
    # be replayed against Django's other signed values (and vice versa).
    return hmac.new(
        settings.SECRET_KEY.encode(), b"birr-auth-access-token-v1", hashlib.sha256
    ).hexdigest()


def _access_ttl() -> timedelta:
    return timedelta(seconds=settings.AUTH_ACCESS_TOKEN_SECONDS)


def _refresh_ttl() -> timedelta:
    return timedelta(days=settings.AUTH_REFRESH_TOKEN_DAYS)


@dataclass(frozen=True)
class Session:
    access_token: str
    refresh_token: str
    expires_in: int
    user: User

    def as_payload(self) -> dict:
        user = self.user
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "token_type": "bearer",
            "expires_in": self.expires_in,
            "user": {
                "id": str(user.public_id),
                "email": user.email,
                "is_guest": user.is_guest,
                "has_password": bool(user.password),
                "full_name": user.full_name,
                "preferred_home": user.preferred_home,
            },
        }


def issue_access_token(user: User) -> str:
    now = timezone.now()
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": str(user.pk),
        "uid": str(user.public_id),
        "guest": user.is_guest,
        "iat": int(now.timestamp()),
        "exp": int((now + _access_ttl()).timestamp()),
        "typ": "access",
    }
    return jwt.encode(claims, _signing_key(), algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    try:
        claims = jwt.decode(
            token,
            _signing_key(),
            algorithms=[ALGORITHM],
            audience=AUDIENCE,
            issuer=ISSUER,
            options={"require": ["sub", "exp", "iat", "aud", "iss"]},
        )
    except jwt.InvalidTokenError as exc:
        raise InvalidToken(type(exc).__name__) from exc
    if claims.get("typ") != "access":
        raise InvalidToken("not an access token")
    return claims


def _new_refresh_token(user: User, family: uuid.UUID | None = None) -> str:
    raw = secrets.token_urlsafe(32)
    RefreshToken.objects.create(
        user=user,
        family=family or uuid.uuid4(),
        token_hash=RefreshToken.hash(raw),
        expires_at=timezone.now() + _refresh_ttl(),
    )
    return raw


def start_session(user: User) -> Session:
    """Issue a fresh access + refresh pair in a new token family."""
    return Session(
        access_token=issue_access_token(user),
        refresh_token=_new_refresh_token(user),
        expires_in=int(_access_ttl().total_seconds()),
        user=user,
    )


def rotate(raw_refresh_token: str) -> Session:
    """Exchange a refresh token for a new pair; detect and punish reuse.

    A token reused within ``AUTH_REFRESH_REUSE_GRACE_SECONDS`` of its rotation
    is a race between two tabs refreshing at once, not theft: it is refused
    without revoking anything, and the client re-reads the pair the other tab
    stored. A later reuse revokes the family.
    """
    now = timezone.now()
    grace = timedelta(seconds=settings.AUTH_REFRESH_REUSE_GRACE_SECONDS)
    with transaction.atomic():
        row = (
            RefreshToken.objects.select_for_update()
            .select_related("user")
            .filter(token_hash=RefreshToken.hash(raw_refresh_token or ""))
            .first()
        )
        if row is None or row.revoked_at is not None or row.expires_at <= now:
            raise InvalidToken("unknown, revoked or expired refresh token")
        if row.used_at is None:
            row.used_at = now
            row.save(update_fields=["used_at"])
            return Session(
                access_token=issue_access_token(row.user),
                refresh_token=_new_refresh_token(row.user, family=row.family),
                expires_in=int(_access_ttl().total_seconds()),
                user=row.user,
            )
        if row.used_at > now - grace:
            raise InvalidToken("refresh token already rotated")
        # A long-rotated token came back: someone holds a copy. Commit the
        # revocation before raising, or the rollback would undo it.
        RefreshToken.objects.filter(family=row.family, revoked_at__isnull=True).update(
            revoked_at=now
        )
    raise InvalidToken("refresh token reuse detected")


def revoke_family(raw_refresh_token: str) -> None:
    """Sign out the session this refresh token belongs to (idempotent)."""
    row = RefreshToken.objects.filter(
        token_hash=RefreshToken.hash(raw_refresh_token or "")
    ).first()
    if row is not None:
        RefreshToken.objects.filter(family=row.family, revoked_at__isnull=True).update(
            revoked_at=timezone.now()
        )


def revoke_all(user: User, *, except_family: uuid.UUID | None = None) -> None:
    """Sign the user out everywhere (after a password reset or change)."""
    tokens = RefreshToken.objects.filter(user=user, revoked_at__isnull=True)
    if except_family is not None:
        tokens = tokens.exclude(family=except_family)
    tokens.update(revoked_at=timezone.now())


def family_of(raw_refresh_token: str) -> uuid.UUID | None:
    row = RefreshToken.objects.filter(
        token_hash=RefreshToken.hash(raw_refresh_token or "")
    ).first()
    return row.family if row else None
