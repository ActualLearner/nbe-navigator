import asyncio
from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from drfasyncview import AsyncAPIView
from django.db.models import Count
from .models import ChatMessage, ChatSession
from .serializers import MessageSerializer, SessionDetailSerializer, SessionSerializer
from .services.rag_chain import RagChatBot

_bot: RagChatBot | None = None
_bot_lock = None


def _get_lock() -> asyncio.Lock:
    global _bot_lock
    if _bot_lock is None:
        _bot_lock = asyncio.Lock()
    return _bot_lock


async def get_bot() -> RagChatBot:
    global _bot
    async with _get_lock():
        if _bot is None:
            _bot = await RagChatBot.create()
    return _bot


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
    async def post(self, request, session_id):
        content = request.data.get("content")
        if not content:
            return Response(
                {"error": "content is required"}, status=status.HTTP_400_BAD_REQUEST
            )

        try:
            session = await ChatSession.objects.aget(pk=session_id)
        except ChatSession.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        history_rows = [msg async for msg in session.messages.order_by("created_at")]
        history = RagChatBot.build_history(history_rows)

        await session.messages.acreate(
            role=ChatMessage.Role.HUMAN,
            content=content,
        )

        try:
            bot = await get_bot()
            answer, session_name = await bot.ask(content, history)
        except Exception as e:
            return Response(
                {"detail": f"Service error: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        ai_message = await session.messages.acreate(
            role=ChatMessage.Role.AI,
            content=answer,
        )

        if session_name:
            session.name = session_name
            await session.asave(update_fields=["name"])

        return Response(
            MessageSerializer(ai_message).data,
            status=status.HTTP_201_CREATED,
        )
