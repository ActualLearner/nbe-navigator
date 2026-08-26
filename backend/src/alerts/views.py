import logging

from django.conf import settings
from django.shortcuts import get_object_or_404, render
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AlertSubscription
from .serializers import AlertSubscriptionSerializer

logger = logging.getLogger(__name__)


class SubscriptionListCreateView(APIView):
    def get(self, request):
        subscriptions = AlertSubscription.objects.filter(user=request.user)
        serializer = AlertSubscriptionSerializer(subscriptions, many=True)
        return Response(serializer.data)

    def post(self, request):
        serializer = AlertSubscriptionSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        created = not AlertSubscription.objects.filter(
            user=request.user, source=serializer.validated_data.get("source")
        ).exists()
        subscription = serializer.save()
        return Response(
            AlertSubscriptionSerializer(subscription).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class SubscriptionDeleteView(APIView):
    def delete(self, request, pk: int):
        # Owner-scoped and fail closed: another user's id is a 404.
        subscription = get_object_or_404(AlertSubscription, pk=pk, user=request.user)
        subscription.delete()
        logger.info("User %s deleted alert subscription %s", request.user.pk, pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class UnsubscribeView(APIView):
    """One-click unsubscribe (#79): token-bearing GET, no login required.

    Tokens are single-purpose — deleting the subscription destroys its token,
    so a spent link can never unsubscribe anything twice.
    """

    # Bearer-auth is deliberately off: email links are clicked logged out.
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, token: str):
        subscription = AlertSubscription.objects.filter(unsubscribe_token=token).first()
        if subscription is None:
            return render(request, "alerts/unsubscribe_invalid.html", status=404)
        user_pk = subscription.user_id
        subscription.delete()
        logger.info("Alert unsubscribe via token for user %s", user_pk)
        return render(
            request,
            "alerts/unsubscribe_done.html",
            {"preferences_url": f"{settings.SITE_URL}/account"},
        )
