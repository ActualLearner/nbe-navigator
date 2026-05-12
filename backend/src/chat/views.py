import logging

from django.db.models import Count
from adrf.views import APIView as AsyncAPIView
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

logger = logging.getLogger("chat.views")


def _build_history(messages: list[ChatMessage]) -> list[BaseMessage]:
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
    """
    CRUD for ChatSessions.  Every queryset is filtered to request.user so a
    user can never see, modify, or delete another user's sessions.
    """

    def get_queryset(self):
        return (
            ChatSession.objects.filter(user=self.request.user)
            .annotate(message_count=Count("messages"))
            .order_by("-created_at")
        )

    def get_serializer_class(self):
        if self.action == "retrieve":
            return SessionDetailSerializer
        return SessionSerializer

    def perform_create(self, serializer):
        # Bind the new session to the authenticated user.
        serializer.save(user=self.request.user)


# ── Message ViewSet ───────────────────────────────────────────────────────────


class MessageViewSet(
    mixins.ListModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = MessageSerializer

    def _get_session(self) -> ChatSession:
        """Return the session only if it belongs to request.user."""
        session_id = self.kwargs["session_id"]
        try:
            return ChatSession.objects.get(pk=session_id, user=self.request.user)
        except ChatSession.DoesNotExist:
            # Return 404 regardless of whether the session exists but belongs
            # to another user — do not leak existence.
            raise NotFound()

    def get_queryset(self):
        session = self._get_session()
        return ChatMessage.objects.filter(session=session).order_by("created_at")


# ── Chat endpoint ─────────────────────────────────────────────────────────────


class ChatEndpoint(AsyncAPIView):
    """
    POST /api/sessions/<session_id>/messages/ask/

    Validates input, enforces user ownership of the session, runs the RAG
    chain, persists both turns, and returns the AI message.
    """

    async def post(self, request, session_id):
        # ── 1. Validate input ─────────────────────────────────────────────────
        input_serializer = ChatMessageInputSerializer(data=request.data)
        if not input_serializer.is_valid():
            return Response(input_serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        content: str = input_serializer.validated_data["content"]

        # ── 2. Fetch session — enforce ownership ──────────────────────────────
        try:
            session = await ChatSession.objects.aget(pk=session_id, user=request.user)
        except ChatSession.DoesNotExist:
            # 404 whether it doesn't exist or belongs to someone else.
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        # ── 3. Build history ──────────────────────────────────────────────────
        history_rows = [msg async for msg in session.messages.order_by("created_at")]
        history = _build_history(history_rows)

        # ── 4. Persist human message ──────────────────────────────────────────
        # Written before the LLM call so it's in history if the user retries.
        # If the LLM call fails, the orphaned message is harmless — on retry
        # the LLM will see "Q: ... A: [nothing]" and answer correctly.
        await session.messages.acreate(role=ChatMessage.Role.HUMAN, content=content)

        # ── 5. Run RAG chain ──────────────────────────────────────────────────
        try:
            bot = await RagChatBot.create()
            answer, session_name, source_urls = await bot.ask(content, history)
        except Exception:
            logger.exception(
                "RAG chain failed for session %s (user %s)",
                session_id,
                request.user.id,
            )
            return Response(
                {
                    "detail": "An error occurred while processing your request. Please try again."
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # ── 6. Persist AI reply ───────────────────────────────────────────────
        ai_message = await session.messages.acreate(
            role=ChatMessage.Role.AI,
            content=answer,
        )

        if session_name:
            session.name = session_name
            await session.asave(update_fields=["name"])

        response_data = MessageSerializer(ai_message).data
        response_data["source_urls"] = source_urls

        return Response(response_data, status=status.HTTP_201_CREATED)
