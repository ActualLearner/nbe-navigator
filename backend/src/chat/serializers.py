import unicodedata

from rest_framework import serializers

from .models import CHAT_MESSAGE_MAX_LENGTH, ChatMessage, ChatSession

# ── Helpers ───────────────────────────────────────────────────────────────────


def _strip_control_characters(value: str) -> str:
    """
    Remove C0/C1 control characters (except normal whitespace: tab, LF, CR).
    Blocks null bytes, escape sequences, and other non-printable characters
    that have no legitimate place in a chat message.
    """
    return "".join(
        ch for ch in value if unicodedata.category(ch) != "Cc" or ch in "\t\n\r"
    )


# ── Input serializer (write path) ─────────────────────────────────────────────


class ChatMessageInputSerializer(serializers.Serializer):
    """Validates an incoming user message before it touches the DB or LLM."""

    content = serializers.CharField(
        min_length=1,
        max_length=CHAT_MESSAGE_MAX_LENGTH,
        trim_whitespace=True,
        error_messages={
            "blank": "Message must not be empty.",
            "max_length": (
                f"Message exceeds the {CHAT_MESSAGE_MAX_LENGTH}-character limit."
            ),
        },
    )
    document_ids = serializers.ListField(
        child=serializers.IntegerField(), required=False, allow_empty=True, default=list
    )

    def validate_content(self, value: str) -> str:
        return _strip_control_characters(value)


# ── Read serializers (response path) ─────────────────────────────────────────


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatMessage
        fields = ["id", "session", "role", "content", "source_urls", "created_at"]
        read_only_fields = ["id", "session", "role", "source_urls", "created_at"]


class SessionSerializer(serializers.ModelSerializer):
    message_count = serializers.SerializerMethodField()

    def get_message_count(self, obj):
        if hasattr(obj, "message_count"):
            return obj.message_count
        return obj.messages.count()

    class Meta:
        model = ChatSession
        fields = ["id", "name", "created_at", "message_count"]
        read_only_fields = ["id", "created_at"]


class SessionDetailSerializer(SessionSerializer):
    messages = MessageSerializer(many=True, read_only=True)

    class Meta(SessionSerializer.Meta):
        fields = ["id", "name", "created_at", "message_count", "messages"]
