"""Alert email rendering and sending (#78, D9/D11).

The provider boundary is one file: swapping Resend SMTP for another
transport means changing :func:`send_alert_email` only.
"""

import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse

logger = logging.getLogger(__name__)


def document_detail_url(document) -> str:
    return f"{settings.SITE_URL}/documents/{document.id}/"


def unsubscribe_url(subscription) -> str:
    path = reverse("alert-unsubscribe", args=[subscription.unsubscribe_token])
    return f"{settings.BACKEND_URL}{path}"


def render_alert_email(document, subscription) -> dict:
    """Return {subject, body, html} for one new-document alert."""
    src = document.source
    title = document.title or document.filename
    context = {
        "title": title,
        "source_name": src.name,
        "category": document.category or "Uncategorised",
        "publication_date": document.publication_date,
        "summary": document.summary or "Summary pending.",
        "detail_url": document_detail_url(document),
        "official_url": document.source_url,
        "unsubscribe_url": unsubscribe_url(subscription),
        "preferences_url": f"{settings.SITE_URL}/account",
    }
    return {
        "subject": f"New at {src.name}: {title}",
        "body": render_to_string("alerts/email/new_document.txt", context),
        "html": render_to_string("alerts/email/new_document.html", context),
        "unsubscribe_url": context["unsubscribe_url"],
    }


def send_alert_email(to_email: str, rendered: dict) -> None:
    message = EmailMultiAlternatives(
        subject=rendered["subject"],
        body=rendered["body"],
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[to_email],
    )
    message.attach_alternative(rendered["html"], "text/html")
    # Gmail/Yahoo bulk-sender requirement (#79): headers point at the same
    # one-click endpoint as the footer link.
    message.extra_headers = {
        "List-Unsubscribe": f"<{rendered['unsubscribe_url']}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }
    message.send()


def send_document_alert(document, subscription, to_email: str) -> None:
    rendered = render_alert_email(document, subscription)
    send_alert_email(to_email, rendered)
    logger.info(
        "Alert email sent for subscription %s, document %s",
        subscription.pk,
        document.pk,
    )
