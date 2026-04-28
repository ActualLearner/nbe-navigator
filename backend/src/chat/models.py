import uuid
from django.db import models

CHAT_MESSAGE_MAX_LENGTH = 4000


class ChatSession(models.Model):
    name = models.CharField(max_length=225, blank=True, null=True)
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return str(self.id)


class ChatMessage(models.Model):
    class Role(models.TextChoices):
        HUMAN = "human", "Human"
        AI = "ai", "AI"

    session = models.ForeignKey(
        ChatSession,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"[{self.role}] {self.content[:60]}"
