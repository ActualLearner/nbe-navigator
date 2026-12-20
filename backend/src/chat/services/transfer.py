"""Guest → account chat transfer (#144).

Supabase forbids signing in with a password *over* an anonymous session, so
a guest who signs in to an existing account would otherwise orphan their
chats. Flow: the still-authenticated guest mints a one-time transfer token
(raw token returned once, only the SHA-256 hash stored, 15-minute expiry);
after the password sign-in succeeds, the client redeems the token and the
backend reassigns the anonymous user's chat sessions (and saved documents)
to the now-authenticated user. Fail-safe: an invalid/expired/used token
leaves everything exactly as before the feature — never worse.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from chat.models import ChatSession, ChatTransferToken

TRANSFER_TOKEN_TTL_MINUTES = 15

GENERIC_INVALID_MESSAGE = "This transfer link is invalid or has expired."


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def mint_transfer_token(anonymous_user) -> str:
    """Mint a one-time token for ``anonymous_user``; returns the raw token."""
    raw_token = secrets.token_urlsafe(32)
    ChatTransferToken.objects.create(
        token_hash=_hash_token(raw_token),
        anonymous_user=anonymous_user,
        expires_at=timezone.now() + timedelta(minutes=TRANSFER_TOKEN_TTL_MINUTES),
    )
    return raw_token


@transaction.atomic
def claim_transfer_token(raw_token: str, permanent_user) -> int:
    """Redeem ``raw_token``: move the guest's data to ``permanent_user``.

    Returns the number of chat sessions moved. Raises ``ValueError`` when
    the token is unknown, expired, or already used — redemption is atomic
    (single-use via a conditional update), so concurrent claims cannot both
    succeed.
    """
    now = timezone.now()
    claimed = ChatTransferToken.objects.filter(
        token_hash=_hash_token(raw_token or ""),
        used_at__isnull=True,
        expires_at__gt=now,
    ).update(used_at=now)
    if not claimed:
        raise ValueError(GENERIC_INVALID_MESSAGE)

    token = ChatTransferToken.objects.get(token_hash=_hash_token(raw_token))
    # Postcondition (DBC): the conditional update above marked the token used
    # and it has not expired — anything else is an impossible state.
    assert token.used_at is not None, "claimed token must be marked used"
    assert token.expires_at > now, "claimed token cannot be expired"
    guest = token.anonymous_user
    moved_sessions = ChatSession.objects.filter(user=guest).update(user=permanent_user)
    # Saved documents ride along — same owner, same rationale.
    from documents.models import SavedDocument

    duplicate_document_ids = SavedDocument.objects.filter(user=permanent_user).values(
        "document_id"
    )
    SavedDocument.objects.filter(
        user=guest, document_id__in=duplicate_document_ids
    ).delete()
    SavedDocument.objects.filter(user=guest).update(user=permanent_user)
    return moved_sessions
