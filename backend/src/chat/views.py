import uuid
import json
import asyncio
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from .services.rag_chain import RagChatBot

_bot: RagChatBot | None = None
_bot_lock = None


def _get_lock():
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


@csrf_exempt
@require_http_methods(["POST"])
async def chat_endpoint(request):
    try:
        body = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    user_message = body.get("message")
    session_id = body.get("session_id") or str(uuid.uuid4())

    if not user_message:
        return JsonResponse({"error": "Message is required"}, status=400)

    try:
        bot = await get_bot()
        response = await bot.ask(user_message, session_id)
        return JsonResponse({"session_id": session_id, "response": response["answer"]})

    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)
