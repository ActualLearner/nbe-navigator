import logging

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AlertDelivery, AlertSubscription, WatchlistEntry
from .serializers import (
    AlertInboxSerializer,
    AlertSubscriptionSerializer,
    WatchlistEntrySerializer,
)
from .services.mailer import user_from_token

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
    """The link in every alert email: GET shows a button, POST stops all emails.

    Mail scanners open every link in a message, so a GET must change nothing. Mail
    programs send the POST themselves (RFC 8058); the page's button sends the same.
    """

    # Bearer-auth is deliberately off: email links are clicked logged out.
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    def _page(self, request, name: str, status: int = 200):
        context = {"preferences_url": f"{settings.SITE_URL}/account"}
        return render(request, f"alerts/{name}.html", context, status=status)

    def get(self, request, token: str):
        if user_from_token(token) is None:
            return self._page(request, "unsubscribe_invalid", status=404)
        return self._page(request, "unsubscribe")

    def post(self, request, token: str):
        if request.data.get("List-Unsubscribe") != "One-Click":
            return Response(status=status.HTTP_400_BAD_REQUEST)
        user = user_from_token(token)
        if user is None:
            return self._page(request, "unsubscribe_invalid", status=404)
        with transaction.atomic():
            AlertSubscription.objects.filter(user=user).delete()
            WatchlistEntry.objects.filter(user=user).delete()
        logger.info("User %s stopped all alert emails", user.pk)
        return self._page(request, "unsubscribe_done")


class WatchlistListCreateView(APIView):
    def get(self, request):
        entries = (
            WatchlistEntry.objects.filter(user=request.user)
            .select_related("document", "document__source")
            .defer("document__extracted_markdown")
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


INBOX_PAGE_SIZE = 20


class InboxListView(APIView):
    def get(self, request):
        qs = (
            AlertDelivery.objects.filter(user=request.user)
            .select_related(
                "event__document", "event__amended_document", "event__source"
            )
            .defer(
                "event__document__extracted_markdown",
                "event__amended_document__extracted_markdown",
            )
            .order_by("-id")
        )
        unread_only = request.query_params.get("unread", "").lower() in ("true", "1")
        if unread_only:
            qs = qs.filter(read_at__isnull=True)

        # Cursor-based pagination: "before" is the last delivery id seen by the
        # client. This is stable even when mark-read mutates the queryset mid-session
        # (unlike page-number pagination which would skip rows after a deletion/update).
        before_id = request.query_params.get("before")
        if before_id is not None:
            try:
                qs = qs.filter(id__lt=int(before_id))
            except (ValueError, TypeError):
                return Response(
                    {"detail": "Invalid cursor: 'before' must be a positive integer."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        unread_count = AlertDelivery.objects.filter(
            user=request.user, read_at__isnull=True
        ).count()

        # Fetch one extra to know whether more pages exist
        batch = list(qs[: INBOX_PAGE_SIZE + 1])
        has_more = len(batch) > INBOX_PAGE_SIZE
        results = batch[:INBOX_PAGE_SIZE]

        serializer = AlertInboxSerializer(results, many=True)
        return Response(
            {
                "results": serializer.data,
                "has_more": has_more,
                "unread_count": unread_count,
            }
        )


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
