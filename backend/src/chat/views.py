import json
import logging
import time
from typing import cast

from adrf.views import APIView as AsyncAPIView
from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Count
from django.http import StreamingHttpResponse
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle
from rest_framework.views import APIView

from core.prompts import AIMessage, BaseMessage, HumanMessage
from users.models import User

from .models import ChatMessage, ChatSession
from .serializers import (
    ChatMessageInputSerializer,
    MessageFeedbackInputSerializer,
    MessageSerializer,
    SessionDetailSerializer,
    SessionSerializer,
)
from .services.citations import strip_citation_markers
from .services.rag_chain import RagChatBot
from .services.rate_limits import (
    RateLimitExceeded,
    client_key,
    daily_allowance,
    refund_answer,
    spend_answer,
)
from .services.structured_retrieval import document_cards

logger = logging.getLogger("chat.views")

# How many prior messages are replayed to the LLM per turn. Long sessions
# otherwise grow the prompt without bound (cost + context-window overflow);
# 20 turns is far more context than follow-up rephrasing needs.
HISTORY_MESSAGE_LIMIT = 20


def _sse_data(payload: dict) -> str:
    return f"data: {json.dumps(payload, cls=DjangoJSONEncoder)}\n\n"


@sync_to_async
def _build_history(messages: list[ChatMessage]) -> list[BaseMessage]:
    cards = document_cards(id for msg in messages for id in msg.answer_document_ids)
    result: list[BaseMessage] = []
    for msg in messages:
        if msg.role == ChatMessage.Role.HUMAN:
            result.append(HumanMessage(content=msg.content))
        else:
            # A stored answer's [n] markers number an earlier turn's
            # excerpts; replayed as-is they would invite the model to cite
            # this turn's excerpts with stale numbers.
            content = strip_citation_markers(msg.content)
            # The documents listed under an answer: "summarize the second one".
            titles = [cards[i]["title"] for i in msg.answer_document_ids if i in cards]
            result.append(AIMessage(content="\n- ".join([content, *titles])))
    return result


@sync_to_async
def _persist_ai_reply(
    session_id,
    answer,
    source_urls,
    answer_document_ids,
    citations,
    duration_ms,
):
    """Save a completed reply."""
    return ChatMessage.objects.create(
        session_id=session_id,
        role=ChatMessage.Role.AI,
        content=answer,
        source_urls=source_urls,
        answer_document_ids=answer_document_ids,
        citations=citations,
        duration_ms=duration_ms,
    )


def _until(moment) -> str:
    """'about 5 hours' / 'about 20 minutes' from now, for limit messages."""
    minutes = max(int((moment - timezone.now()).total_seconds() // 60), 1)
    if minutes >= 90:
        return f"about {round(minutes / 60)} hours"
    return f"about {minutes} minute{'s' if minutes != 1 else ''}"


def _limit_response(exc: RateLimitExceeded) -> Response:
    if exc.kind == "per_minute":
        detail = "You're sending messages too quickly. Wait a moment and try again."
        code = "rate_limited_burst"
    elif exc.scope == "account":
        detail = (
            f"You've used today's {exc.limit} answers. More in {_until(exc.reset_at)}."
        )
        code = "rate_limited_daily"
    else:
        account_daily = (
            (getattr(settings, "ANSWER_LIMITS", None) or {}).get("account") or {}
        ).get("per_day")
        more = (
            f"Sign in for {account_daily} a day"
            if account_daily
            else "Sign in to keep going"
        )
        if exc.scope == "guest_ip":
            detail = (
                "Free answers from your network are used up for today. "
                f"{more}; your chats come with you."
            )
        else:
            detail = (
                f"You've used today's {exc.limit} free answers. "
                f"{more}; your chats come with you."
            )
        code = "guest_quota_exhausted"
    return Response(
        {
            "detail": detail,
            "user_message": detail,
            "code": code,
            "reset_at": exc.reset_at.isoformat(),
        },
        status=status.HTTP_429_TOO_MANY_REQUESTS,
    )


# ── Session ViewSet ───────────────────────────────────────────────────────────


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
            ChatSession.objects.filter(user=cast(User, self.request.user))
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
            return ChatSession.objects.get(
                pk=session_id, user=cast(User, self.request.user)
            )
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

        # ── 3. Answer allowance — before any LLM work (fail fast, no cost) ──
        # Guests also draw on their network's daily cap. A failed answer is
        # refunded below. The counter writes are sync ORM, off the event loop.
        client = client_key(BaseThrottle().get_ident(request))
        spent_at = timezone.now()
        try:
            await sync_to_async(spend_answer)(request.user, client=client, now=spent_at)
        except RateLimitExceeded as exc:
            return _limit_response(exc)

        async def refund():
            await sync_to_async(refund_answer)(
                request.user, client=client, spent_at=spent_at
            )

        # ── 4. Build history ──────────────────────────────────────────────────
        # Most recent messages only, restored to chronological order.
        history_rows = [
            msg
            async for msg in session.messages.order_by("-created_at", "-id")[
                :HISTORY_MESSAGE_LIMIT
            ]
        ]
        # Asked again after a failure: answer the saved question, don't add another.
        unanswered = history_rows[0] if history_rows else None
        if unanswered and not (
            unanswered.role == ChatMessage.Role.HUMAN and unanswered.content == content
        ):
            unanswered = None
        history = await _build_history(
            list(reversed(history_rows[1:] if unanswered else history_rows))
        )

        # ── 5. Persist human message ──────────────────────────────────────────
        # Written before the LLM call so it's in history if the user retries.
        # Intentionally retained if the streaming call fails after this point:
        # deleting it would make the user's turn vanish. It's only removed if
        # bot setup fails below, since in that case no turn actually happened.
        if unanswered:
            human_msg = unanswered
            if document_ids and human_msg.documents_context != document_ids:
                human_msg.documents_context = document_ids
                await human_msg.asave(update_fields=["documents_context"])
        else:
            human_msg = await session.messages.acreate(
                role=ChatMessage.Role.HUMAN,
                content=content,
                documents_context=document_ids,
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
            bot = await RagChatBot.create()
        except Exception:
            await human_msg.adelete()
            await refund()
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
                    citations = [c.as_dict() for c in result.citations]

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
                        answer,
                        source_urls,
                        answer_document_ids,
                        citations,
                        int((time.monotonic() - started_at) * 1000),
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
                    # The corrected answer (citation markers renumbered, title
                    # and document tags stripped) replaces the streamed text.
                    response_data["content"] = answer
                    if event.get("small_talk"):
                        await refund()
                    allowance = await sync_to_async(daily_allowance)(request.user)
                    response_data["answers"] = allowance and allowance.as_dict()

                    yield _sse_data(response_data)
            except Exception:
                # Keep the human message: the user's turn should persist so a
                # retry has context, rather than silently vanishing on error.
                # Our failure shouldn't cost the user an answer.
                await refund()
                logger.exception(
                    "RAG chain failed for session %s (user %s)",
                    session_id,
                    request.user.id,
                )
                payload = {
                    "error": "RAG chain failed.",
                    "user_message": (
                        "The answer didn't come through. It wasn't counted "
                        "against your answers for today."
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
