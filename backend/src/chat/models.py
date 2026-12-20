import uuid

from django.db import models

CHAT_MESSAGE_MAX_LENGTH = 4000


class ChatSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        "users.User",
        on_delete=models.CASCADE,
        related_name="sessions",
        null=True,
        blank=True,
        db_index=True,
    )
    name = models.CharField(max_length=225, blank=True, null=True)  # noqa: DJ001  # NULL = not yet titled
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.name or 'Unnamed'} ({self.id})"


class ChatMessage(models.Model):
    class Role(models.TextChoices):
        HUMAN = "human", "Human"
        AI = "ai", "AI"

    class Feedback(models.TextChoices):
        UP = "up", "Up"
        DOWN = "down", "Down"

    session = models.ForeignKey(
        ChatSession,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField()
    source_urls = models.JSONField(default=list, blank=True)
    documents_context = models.JSONField(default=list, blank=True)
    answer_document_ids = models.JSONField(default=list, blank=True)
    # None = no feedback yet. "up"/"down" once the user has rated the message.
    feedback = models.CharField(  # noqa: DJ001  # NULL = not rated
        max_length=4,
        choices=Feedback.choices,
        null=True,
        blank=True,
        db_index=True,
    )
    # Wall-clock milliseconds from request received to final answer persisted.
    # NULL for human turns and any turn that never completed.
    duration_ms = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"[{self.role}] {self.content[:60]}"


class RateLimitCounter(models.Model):
    """Per-user, per-action spend in fixed UTC windows (D36, #143).

    One row per (user, action, window_kind, window_start); count is spent with an
    atomic conditional ``UPDATE ... WHERE count < limit`` so concurrent
    requests can never overshoot the limit. Fixed windows (day/minute) keep
    the 429 reset time trivially stateable. Browsing/index/search are never
    counted — only LLM-costing actions appear here.
    """

    user = models.ForeignKey(
        "users.User",
        on_delete=models.CASCADE,
        related_name="rate_limit_counters",
    )
    action = models.CharField(max_length=32)
    window_kind = models.CharField(
        max_length=10,
        choices=[("per_day", "Per day"), ("per_minute", "Per minute")],
    )
    window_start = models.DateTimeField()
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "action", "window_kind", "window_start"],
                name="chat_ratelimit_unique_window",
            ),
            models.CheckConstraint(
                condition=models.Q(window_kind__in=["per_day", "per_minute"]),
                name="chat_ratelimit_valid_window_kind",
            ),
        ]
        indexes = [
            models.Index(
                fields=["user", "action", "window_start"],
                name="chat_ratelimit_user_action_idx",
            ),
        ]

    def __str__(self) -> str:
        return (
            f"{self.user_id} {self.action} {self.window_kind} "
            f"@{self.window_start:%Y-%m-%d %H:%M} ×{self.count}"
        )


class ChatTransferToken(models.Model):
    """One-time capability for a guest to carry chats into a real account
    (#144).

    Minted only by an authenticated anonymous (guest) session; redeemed only
    by an authenticated permanent user. Only the SHA-256 hash is stored —
    the raw token is shown once at mint time — and redemption is single-use
    with a short expiry, so a leaked token is near-worthless.
    """

    token_hash = models.CharField(max_length=64, unique=True)
    anonymous_user = models.ForeignKey(
        "users.User",
        on_delete=models.CASCADE,
        related_name="transfer_tokens",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"transfer {self.token_hash[:12]}… for user {self.anonymous_user_id}"
