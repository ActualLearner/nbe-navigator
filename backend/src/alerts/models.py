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
    """One "new document detected" occurrence, created at first insert.

    Never created for re-fetches or re-processed documents (#77); idempotent
    on (source, document).
    """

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
    event_type = models.CharField(
        max_length=32,
        default="new_in_source",
        choices=[
            ("new_in_source", "New in Source"),
            ("amends_watched", "Amends Watched Document"),
        ],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["source", "document"],
                name="alerts_event_unique_source_document",
            ),
        ]
        indexes = [
            models.Index(fields=["document"], name="alerts_event_document_idx"),
        ]

    def __str__(self):
        return f"New document in {self.source.slug}: {self.document}"


class AlertDelivery(models.Model):
    """One send attempt of an event to a user; outbox row (D10).

    Idempotent on (event, user). ``sent`` deliveries are never re-sent;
    ``failed`` ones retry on subsequent runs of the delivery command.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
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
