import unicodedata

from rest_framework import serializers

from .models import CHAT_MESSAGE_MAX_LENGTH, ChatMessage, ChatSession
from .services.structured_retrieval import document_cards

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
        child=serializers.IntegerField(min_value=1),
        required=False,
        allow_empty=True,
        default=list,
        max_length=10,
        error_messages={
            "max_length": "You can scope a question to at most 10 documents.",
        },
    )

    def validate_content(self, value: str) -> str:
        cleaned = _strip_control_characters(value)
        if not cleaned.strip():
            # min_length ran before stripping, so a message of pure control
            # characters (e.g. "\x00") would otherwise persist as empty.
            raise serializers.ValidationError("Message must not be empty.")
        return cleaned

    def validate_document_ids(self, value: list[int]) -> list[int]:
        # Dedupe while preserving order: [7, 7] must scope to document 7,
        # not fail the existence count check with a misleading error.
        return list(dict.fromkeys(value))


# ── Feedback (write path) ─────────────────────────────────────────────────────


class MessageFeedbackInputSerializer(serializers.Serializer):
    """Validates a 👍/👎 rating. null clears previously stored feedback."""

    feedback = serializers.ChoiceField(
        choices=ChatMessage.Feedback.choices,
        allow_null=True,
        required=True,
    )


# ── Read serializers (response path) ─────────────────────────────────────────


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatMessage
        fields = [
            "id",
            "session",
            "role",
            "content",
            "source_urls",
            "citations",
            "feedback",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "session",
            "role",
            "source_urls",
            "citations",
            "feedback",
            "created_at",
        ]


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
    messages = serializers.SerializerMethodField()

    def get_messages(self, session):
        """The conversation as it was shown, with the documents under each answer."""
        messages = list(session.messages.order_by("created_at", "id"))
        cards = document_cards(
            id for message in messages for id in message.answer_document_ids
        )
        return [
            {
                **MessageSerializer(message).data,
                "documents": [
                    cards[id] for id in message.answer_document_ids if id in cards
                ],
            }
            for message in messages
        ]

    class Meta(SessionSerializer.Meta):
        fields = ["id", "name", "created_at", "message_count", "messages"]
