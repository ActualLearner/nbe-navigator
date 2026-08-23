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
    name = models.CharField(max_length=225, blank=True, null=True)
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
    feedback = models.CharField(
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
