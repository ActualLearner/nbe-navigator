"""The alert email (#78, D9/D11).

The provider boundary is one function: another transport than Resend's SMTP means
changing :func:`send_alert_email` only.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

from django.conf import settings
from django.core import signing
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse

from alerts.models import AlertEvent
from users.models import User

logger = logging.getLogger(__name__)

# A site that moves its files can make hundreds of documents look new at once.
MAX_DOCUMENTS = 15
_SALT = "alerts.unsubscribe"


def unsubscribe_url(user: User) -> str:
    """A link that works without signing in, for as long as the email is kept."""
    path = reverse("alert-unsubscribe", args=[signing.dumps(user.pk, salt=_SALT)])
    return f"{settings.BACKEND_URL}{path}"


def user_from_token(token: str) -> User | None:
    try:
        return User.objects.filter(pk=signing.loads(token, salt=_SALT)).first()
    except signing.BadSignature:
        return None


def _join(names: Sequence[str]) -> str:
    return " and ".join(filter(None, [", ".join(names[:-1]), *names[-1:]]))


def _subject(new: list[dict], changes: list[dict]) -> str:
    if len(changes) == 1:
        return f"A law you follow has changed: {changes[0]['law']}"
    if changes:
        return f"{len(changes)} laws you follow have changed"
    if len(new) == 1:
        return f"New from the {new[0]['source']}: {new[0]['title']}"
    sources = sorted({item["source"] for item in new})
    return f"{len(new)} new documents from the {_join(sources)}"


def _item(event: AlertEvent) -> dict:
    document = event.document
    law = event.amended_document
    return {
        "title": document.title or document.filename,
        "source": event.source.name,
        "category": document.category,
        "date": document.publication_date,
        "summary": (document.summary or "").strip(),
        "url": f"{settings.SITE_URL}/documents/{document.pk}",
        "official_url": document.source_url,
        "law": (law.title or law.filename) if law else "",
    }


def render_alert_digest(user: User, events: Sequence[AlertEvent]) -> dict[str, str]:
    """Return {subject, body, html, unsubscribe_url} for one person's news."""
    changes = [_item(event) for event in events if event.amended_document_id]
    told = {event.document_id for event in events if event.amended_document_id}
    new = [_item(event) for event in events if event.document_id not in told]
    # A title taken from a file can hold line breaks, which a subject must not.
    subject = " ".join(_subject(new, changes).split())
    stop_url = unsubscribe_url(user)
    context = {
        "subject": subject,
        "changes": changes,
        "new": new[:MAX_DOCUMENTS],
        "more": len(new[MAX_DOCUMENTS:]),
        "new_url": f"{settings.SITE_URL}/new",
        "preferences_url": f"{settings.SITE_URL}/account",
        "unsubscribe_url": stop_url,
    }
    return {
        "subject": subject,
        "body": render_to_string("alerts/email/digest.txt", context),
        "html": render_to_string("alerts/email/digest.html", context),
        "unsubscribe_url": stop_url,
    }


def send_alert_email(to_email: str, rendered: dict[str, str]) -> None:
    message = EmailMultiAlternatives(
        subject=rendered["subject"],
        body=rendered["body"],
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[to_email],
        # Gmail and Yahoo require these of bulk senders (#79). Mail programs POST to
        # the address; the same link in the footer opens a page with a button.
        headers={
            "List-Unsubscribe": f"<{rendered['unsubscribe_url']}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        },
    )
    message.attach_alternative(rendered["html"], "text/html")
    message.send()


def send_alert_digest(user: User, events: Sequence[AlertEvent]) -> None:
    send_alert_email(user.email, render_alert_digest(user, events))
    logger.info("Alert email sent to user %s: %s events", user.pk, len(events))
