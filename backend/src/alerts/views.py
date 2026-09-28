import logging

from django.conf import settings
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AlertDelivery, AlertSubscription, WatchlistEntry
from .serializers import (
    AlertInboxSerializer,
    AlertSubscriptionSerializer,
    WatchlistEntrySerializer,
)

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


class WatchlistListCreateView(APIView):
    def get(self, request):
        entries = (
            WatchlistEntry.objects.filter(user=request.user)
            .select_related("document", "document__source")
            .order_by("-created_at")
        )
        serializer = WatchlistEntrySerializer(entries, many=True)
        return Response(serializer.data)

    def post(self, request):
        serializer = WatchlistEntrySerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        entry = serializer.save()
        created = getattr(serializer, "_created", True)
        return Response(
            WatchlistEntrySerializer(entry).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class WatchlistDeleteView(APIView):
    def delete(self, request, pk: int):
        entry = get_object_or_404(WatchlistEntry, pk=pk, user=request.user)
        entry.delete()
        logger.info("User %s removed watchlist entry %s", request.user.pk, pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AlertInboxPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 50


class InboxListView(APIView):
    def get(self, request):
        qs = (
            AlertDelivery.objects.filter(user=request.user)
            .select_related("event", "event__document", "event__source")
            .order_by("-created_at")
        )
        unread_only = request.query_params.get("unread", "").lower() in ("true", "1")
        if unread_only:
            qs = qs.filter(read_at__isnull=True)

        unread_count = AlertDelivery.objects.filter(
            user=request.user, read_at__isnull=True
        ).count()

        paginator = AlertInboxPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        serializer = AlertInboxSerializer(page, many=True)
        response = paginator.get_paginated_response(serializer.data)
        response.data["unread_count"] = unread_count
        return response


class InboxMarkReadView(APIView):
    def patch(self, request, pk: int):
        delivery = get_object_or_404(AlertDelivery, pk=pk, user=request.user)
        unread = request.data.get("unread", False)
        if unread:
            delivery.read_at = None
        else:
            if delivery.read_at is None:
                delivery.read_at = timezone.now()
        delivery.save(update_fields=["read_at"])
        return Response(AlertInboxSerializer(delivery).data)


class InboxMarkAllReadView(APIView):
    def post(self, request):
        now = timezone.now()
        updated = AlertDelivery.objects.filter(
            user=request.user, read_at__isnull=True
        ).update(read_at=now)
        return Response({"marked_read": updated, "unread_count": 0})
