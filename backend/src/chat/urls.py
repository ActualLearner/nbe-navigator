from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register(r"sessions", views.SessionViewSet, basename="session")

urlpatterns = [
    path(
        "sessions/transfer-token/",
        views.TransferTokenMintView.as_view(),
        name="session-transfer-token",
    ),
    path(
        "sessions/claim/",
        views.TransferClaimView.as_view(),
        name="session-transfer-claim",
    ),
    path(
        "sessions/<uuid:session_id>/messages/ask/",
        views.ChatEndpoint.as_view(),
        name="ask",
    ),
    path(
        "sessions/<uuid:session_id>/messages/",
        views.MessageViewSet.as_view({"get": "list"}),
        name="session-messages-list",
    ),
    path(
        "sessions/<uuid:session_id>/messages/<int:pk>/",
        views.MessageViewSet.as_view({"delete": "destroy"}),
        name="session-messages-detail",
    ),
    path(
        "sessions/<uuid:session_id>/messages/<int:pk>/feedback/",
        views.MessageFeedbackView.as_view(),
        name="session-message-feedback",
    ),
    path("", include(router.urls)),
]
