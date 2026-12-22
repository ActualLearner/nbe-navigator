"""Alert domain models (v2 M2, #77/#78 — D10, D40).

Outbox pattern: an :class:`AlertEvent` is recorded once per genuinely-new
document during harvest; the delivery command turns events into
:class:`AlertDelivery` rows keyed on ``(event, user)`` so retries can never
double-email.
"""

import secrets

from django.db import models
from django.db.models import Q


def generate_unsubscribe_token() -> str:
    return secrets.token_urlsafe(48)[:64]


class AlertSubscription(models.Model):
    """A user's opt-in to email alerts, per Source or all-sources (D12).

    ``source`` NULL means "all sources". The two partial unique constraints
    together enforce one row per (user, source) including the NULL case,
    which plain unique constraints treat as always-distinct.
    """

    user = models.ForeignKey(
        "users.User",
        on_delete=models.CASCADE,
        related_name="alert_subscriptions",
    )
    source = models.ForeignKey(
        "documents.Source",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="alert_subscriptions",
    )
    # Unused since emails carry a signed link; to be dropped once that is live.
    unsubscribe_token = models.CharField(
        max_length=64, unique=True, default=generate_unsubscribe_token
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "source"],
                condition=Q(source__isnull=False),
                name="alerts_subscription_unique_user_source",
            ),
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(source__isnull=True),
                name="alerts_subscription_unique_user_all_sources",
            ),
        ]

    def __str__(self):
        return f"{self.user} → {self.status_label}"

    @property
    def status_label(self) -> str:
        return self.source.slug if self.source else "all sources"


class AlertEvent(models.Model):
    """An alert occurrence: new document, amendment, or content update.

    Idempotent on (source, document, event_type) for direct events, and
    (source, document, amended_document, event_type) for amendment events.
    """

    class EventType(models.TextChoices):
        NEW_IN_SOURCE = "new_in_source", "New in Source"
        AMENDS_WATCHED = "amends_watched", "Amends Watched Document"
        UPDATED_IN_SOURCE = "updated_in_source", "Updated in Source"

    source = models.ForeignKey(
        "documents.Source",
        on_delete=models.PROTECT,
        related_name="alert_events",
    )
    document = models.ForeignKey(
        "documents.Document",
        on_delete=models.CASCADE,
        related_name="alert_events",
    )
    amended_document = models.ForeignKey(
        "documents.Document",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="amendment_alert_events",
    )
    event_type = models.CharField(
        max_length=32,
        default=EventType.NEW_IN_SOURCE,
        choices=EventType.choices,
    )
    content_hash = models.CharField(
        max_length=64,
        blank=True,
        default="",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["source", "document", "event_type"],
                condition=Q(event_type="new_in_source"),
                name="alerts_event_unique_source_doc_type",
            ),
            models.UniqueConstraint(
                fields=["source", "document", "amended_document", "event_type"],
                condition=Q(event_type="amends_watched"),
                name="alerts_event_unique_source_doc_amended",
            ),
            models.UniqueConstraint(
                fields=["source", "document", "content_hash", "event_type"],
                condition=Q(event_type="updated_in_source"),
                name="alerts_event_unique_source_doc_hash_type",
            ),
        ]
        indexes = [
            models.Index(fields=["document"], name="alerts_event_document_idx"),
            models.Index(fields=["amended_document"], name="alerts_event_amended_idx"),
            models.Index(fields=["content_hash"], name="alerts_event_hash_idx"),
        ]

    def __str__(self):
        if self.event_type == self.EventType.AMENDS_WATCHED and self.amended_document:
            return (
                f"Amendment in {self.source.slug}: {self.document} "
                f"amends {self.amended_document}"
            )
        if self.event_type == self.EventType.UPDATED_IN_SOURCE:
            return f"Updated in {self.source.slug}: {self.document}"
        return f"New document in {self.source.slug}: {self.document}"


class AlertDelivery(models.Model):
    """One send attempt of an event to a user; outbox row (D10).

    Idempotent on (event, user). ``sent`` deliveries are never re-sent;
    ``failed`` ones retry on subsequent runs of the delivery command.
    ``sending`` is a transactional claim, committed only as a final status.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENDING = "sending", "Sending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    event = models.ForeignKey(
        AlertEvent,
        on_delete=models.CASCADE,
        related_name="deliveries",
    )
    user = models.ForeignKey(
        "users.User",
        on_delete=models.CASCADE,
        related_name="alert_deliveries",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    sent_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["event", "user"],
                name="alerts_delivery_unique_event_user",
            ),
        ]
        indexes = [
            models.Index(fields=["status"], name="alerts_delivery_status_idx"),
            models.Index(
                fields=["user", "read_at"], name="alerts_delivery_user_read_idx"
            ),
        ]

    def __str__(self):
        return f"{self.event_id} → {self.user} ({self.status})"


class WatchlistEntry(models.Model):
    """A user's followed document to track amendments and updates (#188)."""

    user = models.ForeignKey(
        "users.User",
        on_delete=models.CASCADE,
        related_name="watchlist_entries",
    )
    document = models.ForeignKey(
        "documents.Document",
        on_delete=models.CASCADE,
        related_name="watchlist_entries",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "document"],
                name="alerts_watchlist_unique_user_document",
            ),
        ]
        indexes = [
            models.Index(fields=["user"], name="alerts_watchlist_user_idx"),
            models.Index(fields=["document"], name="alerts_watchlist_doc_idx"),
        ]

    def __str__(self):
        return f"{self.user} watching {self.document}"
