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
    # Numbered citations of an AI answer, in marker order (#270): a list of
    # {n, document_id, title, source_url, page, page_end}. Empty for human
    # turns, answers that cite nothing, and answers stored before #270.
    # db_default keeps the column insertable by the previous release while the
    # release phase has migrated but old dynos still serve.
    citations = models.JSONField(default=list, db_default=[], blank=True)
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
    """Answers spent in one fixed UTC window (D36; ``chat.services.rate_limits``).

    A row belongs to a user, or, for the guest network cap, to a client key
    (an HMAC of the client's IP, never the address itself). ``count`` is spent
    with an atomic conditional ``UPDATE ... WHERE count < limit``, so
    concurrent requests can never overshoot. Only LLM-costing actions are
    counted.
    """

    user = models.ForeignKey(
        "users.User",
        on_delete=models.CASCADE,
        related_name="rate_limit_counters",
        null=True,
        blank=True,
    )
    client_key = models.CharField(max_length=64, blank=True, default="")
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
            models.UniqueConstraint(
                fields=["client_key", "action", "window_kind", "window_start"],
                condition=~models.Q(client_key=""),
                name="chat_ratelimit_unique_client_window",
            ),
            models.CheckConstraint(
                condition=models.Q(window_kind__in=["per_day", "per_minute"]),
                name="chat_ratelimit_valid_window_kind",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(user__isnull=False, client_key="")
                    | (models.Q(user__isnull=True) & ~models.Q(client_key=""))
                ),
                name="chat_ratelimit_one_owner",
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
