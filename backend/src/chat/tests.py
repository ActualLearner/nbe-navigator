import uuid

from chat.models import ChatMessage, ChatSession
from chat.serializers import MessageSerializer
from django.test import TestCase
from users.models import User


class ChatMessageSourceTests(TestCase):
    def test_message_serializer_includes_source_urls(self):
        user = User.objects.create(supabase_id=uuid.uuid4(), email="chat@example.com")
        session = ChatSession.objects.create(user=user, name="Sources")
        message = ChatMessage.objects.create(
            session=session,
            role=ChatMessage.Role.AI,
            content="Answer with source.",
            source_urls=["https://nbe.gov.et/files/source.pdf"],
        )

        data = MessageSerializer(message).data

        self.assertEqual(data["source_urls"], ["https://nbe.gov.et/files/source.pdf"])
