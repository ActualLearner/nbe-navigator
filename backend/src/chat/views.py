import logging

from django.db.models import Count
from drfasyncview import AsyncAPIView
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from .models import ChatMessage, ChatSession
from .serializers import (
    ChatMessageInputSerializer,
    MessageSerializer,
    SessionDetailSerializer,
    SessionSerializer,
)
from .services.rag_chain import RagChatBot

logger = logging.getLogger(__name__)


def build_history(messages: list[ChatMessage]) -> list[BaseMessage]:
    """Convert ChatMessage rows into LangChain message objects."""
    result = []
    for msg in messages:
        if msg.role == ChatMessage.Role.HUMAN:
            result.append(HumanMessage(content=msg.content))
        else:
            result.append(AIMessage(content=msg.content))
    return result


# ── Session ViewSet ───────────────────────────────────────────────────────────


class SessionViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    def get_queryset(self):
        return ChatSession.objects.annotate(message_count=Count("messages")).order_by(
            "-created_at"
        )

    def get_serializer_class(self):
        if self.action == "retrieve":
            return SessionDetailSerializer
        return SessionSerializer


# ── Message ViewSet ───────────────────────────────────────────────────────────


class MessageViewSet(
    mixins.ListModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = MessageSerializer

    def get_queryset(self):
        session_id = self.kwargs["session_id"]
        if not ChatSession.objects.filter(pk=session_id).exists():
            raise NotFound()
        return ChatMessage.objects.filter(session_id=session_id)


# ── Chat endpoint ─────────────────────────────────────────────────────────────


class ChatEndpoint(AsyncAPIView):
    """
    POST /api/sessions/<session_id>/messages/ask/
    """

    async def post(self, request, session_id):
        input_serializer = ChatMessageInputSerializer(data=request.data)
        if not input_serializer.is_valid():
            return Response(input_serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        content: str = input_serializer.validated_data["content"]

        try:
            session = await ChatSession.objects.aget(pk=session_id)
        except ChatSession.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        history_rows = [msg async for msg in session.messages.order_by("created_at")]
        history = build_history(history_rows)
        await session.messages.acreate(role=ChatMessage.Role.HUMAN, content=content)

        try:
            bot = await RagChatBot.create()
            answer, session_name = await bot.ask(content, history)
        except Exception:
            logger.exception("RAG chain failed for session %s", session_id)
            return Response(
                {
                    "detail": "An error occurred while processing your request. Please try again."
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        ai_message = await session.messages.acreate(
            role=ChatMessage.Role.AI,
            content=answer,
        )

        if session_name:
            session.name = session_name
            await session.asave(update_fields=["name"])

        return Response(
            MessageSerializer(ai_message).data, status=status.HTTP_201_CREATED
        )
