import json
import logging
import time

from adrf.views import APIView as AsyncAPIView
from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.db.models import Count, F
from django.http import StreamingHttpResponse
from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

from core.prompts import AIMessage, BaseMessage, HumanMessage

from .models import ChatMessage, ChatSession
from .serializers import (
    ChatMessageInputSerializer,
    MessageFeedbackInputSerializer,
    MessageSerializer,
    SessionDetailSerializer,
    SessionSerializer,
)
from .services.rag_chain import RagChatBot
from .services.rate_limits import RateLimitExceeded, enforce_chat_message_quota
from .services.tiers import resolve_answer_model
from .services.transfer import (
    GENERIC_INVALID_MESSAGE,
    TRANSFER_TOKEN_TTL_MINUTES,
    claim_transfer_token,
    mint_transfer_token,
)

logger = logging.getLogger("chat.views")

# How many prior messages are replayed to the LLM per turn. Long sessions
# otherwise grow the prompt without bound (cost + context-window overflow);
# 20 turns is far more context than follow-up rephrasing needs.
HISTORY_MESSAGE_LIMIT = 20


def _sse_data(payload: dict) -> str:
    return f"data: {json.dumps(payload, cls=DjangoJSONEncoder)}\n\n"


def _build_history(messages: list[ChatMessage]) -> list[BaseMessage]:
    result = []
    for msg in messages:
        if msg.role == ChatMessage.Role.HUMAN:
            result.append(HumanMessage(content=msg.content))
        else:
            result.append(AIMessage(content=msg.content))
    return result


@sync_to_async
def _persist_ai_reply(
    session_id,
    user_id,
    answer,
    source_urls,
    answer_document_ids,
    duration_ms,
    count_for_guest,
):
    """Save a completed reply and its lifetime guest usage atomically."""
    with transaction.atomic():
        message = ChatMessage.objects.create(
            session_id=session_id,
            role=ChatMessage.Role.AI,
            content=answer,
            source_urls=source_urls,
            answer_document_ids=answer_document_ids,
            duration_ms=duration_ms,
        )
        if count_for_guest:
            from users.models import User

            User.objects.filter(pk=user_id).update(
                guest_messages_used=F("guest_messages_used") + 1
            )
        return message


# ── Session ViewSet ───────────────────────────────────────────────────────────


class TransferTokenMintView(APIView):
    """Mint a one-time chat-transfer token (guests only, #144)."""

    def post(self, request):
        if not getattr(request.user, "auth_is_anonymous", False):
            return Response(
                {"detail": "Only guest sessions can mint a transfer token."},
                status=status.HTTP_403_FORBIDDEN,
            )
        token = mint_transfer_token(request.user)
        return Response(
            {
                "token": token,
                "expires_in_minutes": TRANSFER_TOKEN_TTL_MINUTES,
            },
            status=status.HTTP_201_CREATED,
        )


class TransferClaimView(APIView):
    """Redeem a transfer token: move guest chats to the signed-in account."""

    def post(self, request):
        if getattr(request.user, "auth_is_anonymous", False):
            return Response(
                {"detail": "Sign in to a real account to claim guest chats."},
                status=status.HTTP_403_FORBIDDEN,
            )
        raw_token = request.data.get("token")
        if not isinstance(raw_token, str) or not raw_token.strip():
            return Response(
                {"detail": GENERIC_INVALID_MESSAGE},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            moved = claim_transfer_token(raw_token.strip(), request.user)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": "Guest chats transferred.", "sessions": moved})


class SessionViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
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
            raise NotFound() from None

    def get_queryset(self):
        session = self._get_session()
        return ChatMessage.objects.filter(session=session).order_by("created_at")


# ── Feedback endpoint ─────────────────────────────────────────────────────────


class MessageFeedbackView(APIView):
    """POST /api/sessions/<session_id>/messages/<pk>/feedback/

    Stores (or clears) the 👍/👎 rating on a message. Authorization is
    ownership-only: any message in a session owned by request.user accepts
    feedback, regardless of role — simplest contract, no role special-casing.
    """

    def post(self, request, session_id, pk):
        try:
            session = ChatSession.objects.get(pk=session_id, user=request.user)
        except ChatSession.DoesNotExist:
            # 404 whether it doesn't exist or belongs to someone else — do not
            # leak existence.
            raise NotFound() from None

        try:
            message = ChatMessage.objects.get(pk=pk, session=session)
        except ChatMessage.DoesNotExist:
            raise NotFound() from None

        input_serializer = MessageFeedbackInputSerializer(data=request.data)
        if not input_serializer.is_valid():
            return Response(
                {"detail": input_serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        message.feedback = input_serializer.validated_data["feedback"]
        message.save(update_fields=["feedback"])
        return Response({"id": message.id, "feedback": message.feedback})


# ── Chat endpoint ─────────────────────────────────────────────────────────────


class ChatEndpoint(AsyncAPIView):
    """
    POST /api/sessions/<session_id>/messages/ask/

    Validates input, enforces user ownership of the session, runs the RAG
    chain, persists both turns, and returns the AI message.
    """

    async def post(self, request, session_id):  # noqa: C901  # baseline 2026-12; split when next changed
        # Wall-clock start for answer latency capture (duration_ms on the AI
        # message): request received → final content persisted.
        started_at = time.monotonic()

        # ── 1. Validate input ─────────────────────────────────────────────────
        input_serializer = ChatMessageInputSerializer(data=request.data)
        if not input_serializer.is_valid():
            return Response(
                {
                    "detail": input_serializer.errors,
                    "user_message": "Please check your message and try again.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        content: str = input_serializer.validated_data["content"]
        document_ids = input_serializer.validated_data.get("document_ids", [])

        if document_ids:
            from documents.models import Document

            count = await Document.objects.filter(pk__in=document_ids).acount()
            if count != len(document_ids):
                return Response(
                    {"detail": "One or more provided documents do not exist."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        # ── 2. Fetch session — enforce ownership ──────────────────────────────
        try:
            session = await ChatSession.objects.aget(pk=session_id, user=request.user)
        except ChatSession.DoesNotExist:
            # 404 whether it doesn't exist or belongs to someone else.
            return Response(
                {
                    "detail": "Not found.",
                    "user_message": "We could not find that chat session.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        # ── 3. Guest quota — before any LLM work (fail fast, no cost) ────────
        # Anonymous (guest) users get GUEST_MESSAGE_LIMIT completed assistant
        # replies lifetime. The persisted counter survives deleting chat
        # content; signed-in users are unlimited.
        guest_limit = getattr(settings, "GUEST_MESSAGE_LIMIT", 5)
        is_guest = bool(getattr(request.user, "auth_is_anonymous", False))
        guest_replies_used = 0
        if is_guest and guest_limit:
            guest_replies_used = request.user.guest_messages_used
            if guest_replies_used >= guest_limit:
                return Response(
                    {
                        "detail": (
                            f"You've used your {guest_limit} free messages. "
                            "Sign in to keep chatting."
                        ),
                        "code": "guest_quota_exhausted",
                    },
                    status=status.HTTP_429_TOO_MANY_REQUESTS,
                )

        # ── 3b. Per-tier rate limits (D36, #143) — before any LLM work ──────
        # DB-backed counters, fail fast. Guests sit under the #133 lifetime
        # quota above; this adds the tier's daily + burst windows. The
        # counter write is sync ORM — dispatched off the event loop.
        try:
            await sync_to_async(enforce_chat_message_quota)(request.user)
        except RateLimitExceeded as exc:
            if exc.kind == "per_day":
                detail = (
                    f"You've sent {exc.limit} messages today, this workspace's "
                    "daily limit. Your allowance resets at 00:00 UTC."
                )
                code = "rate_limited_daily"
            else:
                detail = (
                    "You're sending messages too quickly. Wait a moment and try again."
                )
                code = "rate_limited_burst"
            return Response(
                {
                    "detail": detail,
                    "user_message": detail,
                    "code": code,
                    "reset_at": exc.reset_at.isoformat(),
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        # ── 4. Build history ──────────────────────────────────────────────────
        # Most recent messages only, restored to chronological order.
        history_rows = [
            msg
            async for msg in session.messages.order_by("-created_at")[
                :HISTORY_MESSAGE_LIMIT
            ]
        ]
        history = _build_history(list(reversed(history_rows)))

        # ── 5. Persist human message ──────────────────────────────────────────
        # Written before the LLM call so it's in history if the user retries.
        # Intentionally retained if the streaming call fails after this point:
        # deleting it would make the user's turn vanish. It's only removed if
        # bot setup fails below, since in that case no turn actually happened.
        human_msg = await session.messages.acreate(
            role=ChatMessage.Role.HUMAN, content=content, documents_context=document_ids
        )

        # Conversational referent (#53): with no explicit ids this turn, hand
        # the orchestrator the most recent document set the conversation
        # pinned — the last AI answer's visible documents or the last human
        # turn's documents_context. Binding is decided inside the pipeline
        # (only conversation-scoped plans use it); history_rows are
        # newest-first and were fetched before this turn's message above.
        fallback_document_ids: list[int] = []
        if not document_ids:
            for msg in history_rows:
                if msg.role == ChatMessage.Role.HUMAN and msg.documents_context:
                    fallback_document_ids = list(msg.documents_context)
                    break
                if msg.role == ChatMessage.Role.AI and msg.answer_document_ids:
                    fallback_document_ids = list(msg.answer_document_ids)
                    break

        # ── 6. Run RAG chain ──────────────────────────────────────────────────
        try:
            bot = await RagChatBot.create(model_name=resolve_answer_model(request.user))
        except Exception:
            await human_msg.adelete()
            logger.exception(
                "RAG bot setup failed for session %s (user %s)",
                session_id,
                request.user.id,
            )
            return Response(
                {
                    "detail": "RAG bot setup failed.",
                    "user_message": (
                        "The assistant is not available right now. Please try again."
                    ),
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        async def event_stream():
            try:
                async for event in bot.stream_answer(
                    content,
                    history,
                    explicit_document_ids=tuple(document_ids),
                    fallback_document_ids=tuple(fallback_document_ids),
                ):
                    if not event.get("done"):
                        yield _sse_data(event)
                        continue

                    result = event["result"]
                    answer = result.answer
                    session_name = event.get("session_name")
                    source_urls = result.source_urls
                    documents = event.get("documents", [])
                    document_tag_ids = event.get("document_tag_ids") or []

                    # When the LLM tagged specific documents inline, persist
                    # only those so the stored answer matches what the user
                    # saw; otherwise keep the full matched set (D21).
                    answer_document_ids = (
                        list(document_tag_ids)
                        if document_tag_ids
                        else [d["id"] for d in documents]
                        if documents
                        else []
                    )
                    ai_message = await _persist_ai_reply(
                        session.id,
                        request.user.id,
                        answer,
                        source_urls,
                        answer_document_ids,
                        int((time.monotonic() - started_at) * 1000),
                        is_guest,
                    )

                    if session_name:
                        # The LLM is asked for 4-7 words but nothing enforces
                        # it; an overlong title would raise DataError on the
                        # 225-char column mid-stream, after the answer already
                        # streamed.
                        session.name = str(session_name)[:225]
                        await session.asave(update_fields=["name"])

                    response_data = MessageSerializer(ai_message).data
                    response_data["source_urls"] = source_urls
                    response_data["documents"] = documents
                    response_data["document_tag_ids"] = list(document_tag_ids)
                    response_data["session_name"] = session_name
                    response_data["done"] = True
                    response_data["content"] = answer
                    if is_guest:
                        response_data["guest_messages_remaining"] = max(
                            guest_limit - guest_replies_used - 1, 0
                        )

                    yield _sse_data(response_data)
            except Exception:
                # Keep the human message: the user's turn should persist so a
                # retry has context, rather than silently vanishing on error.
                logger.exception(
                    "RAG chain failed for session %s (user %s)",
                    session_id,
                    request.user.id,
                )
                payload = {
                    "error": "RAG chain failed.",
                    "user_message": (
                        "The assistant had trouble answering. Please try again."
                    ),
                }
                yield _sse_data(payload)

        response = StreamingHttpResponse(
            event_stream(),
            content_type="text/event-stream",
            status=status.HTTP_201_CREATED,
        )
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response
