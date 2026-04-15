from rest_framework import serializers
from .models import ChatMessage, ChatSession


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatMessage
        fields = ["id", "session", "role", "content", "created_at"]
        read_only_fields = ["id", "session", "role", "created_at"]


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
