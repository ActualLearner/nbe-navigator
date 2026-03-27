import uuid
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from .services.rag_chain import RagChatBot


@api_view(["POST"])
def chat_endpoint(request):
    session_id = request.data.get("session_id")
    user_message = request.data.get("message")

    if not user_message:
        return Response(
            {"error": "Message is required"}, status=status.HTTP_400_BAD_REQUEST
        )

    if not session_id:
        session_id = str(uuid.uuid4())

    bot = RagChatBot()

    try:
        response = bot.ask(user_message, session_id)
        return Response({"response": response, "session_id": session_id})

    except Exception as e:
        print(e)
        return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    finally:
        bot.close()
