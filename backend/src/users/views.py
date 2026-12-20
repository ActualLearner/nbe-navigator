import logging

from rest_framework.response import Response
from rest_framework.views import APIView

from documents.models import SavedDocument

from .serializers import AccountSerializer

logger = logging.getLogger(__name__)


class AccountView(APIView):
    def get(self, request):
        return Response(self._payload(request.user))

    def patch(self, request):
        serializer = AccountSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        logger.info("User %s updated account profile", request.user.pk)
        return Response(self._payload(request.user))

    def _payload(self, user):
        data = AccountSerializer(user).data
        data["stats"] = {
            "saved_documents": SavedDocument.objects.filter(user=user).count(),
        }
        return data
