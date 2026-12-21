"""Move a guest's data into the account they sign in to."""

from __future__ import annotations

from django.db import transaction

from users.models import User


@transaction.atomic
def merge_guest_into(guest: User, account: User) -> int:
    """Reassign the guest's chats and saved documents; returns chats moved.

    Replaces the #144 transfer-token handshake, which existed only because
    Supabase could not sign in over an anonymous session. The guest row is
    kept (its quota counters still apply to that browser's old token) but
    loses its refresh tokens, so it cannot be resumed.
    """
    if not guest.is_guest or guest.pk == account.pk:
        return 0
    from chat.models import ChatSession
    from documents.models import SavedDocument
    from users.models import RefreshToken

    moved = ChatSession.objects.filter(user=guest).update(user=account)
    already_saved = SavedDocument.objects.filter(user=account).values("document_id")
    SavedDocument.objects.filter(user=guest, document_id__in=already_saved).delete()
    SavedDocument.objects.filter(user=guest).update(user=account)
    RefreshToken.objects.filter(user=guest).delete()
    return moved
