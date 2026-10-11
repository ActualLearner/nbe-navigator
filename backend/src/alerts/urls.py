from django.urls import path

from .views import (
    InboxListView,
    InboxMarkAllReadView,
    InboxMarkReadView,
    SubscriptionDeleteView,
    SubscriptionListCreateView,
    UnsubscribeView,
    WatchlistDeleteView,
    WatchlistListCreateView,
)

urlpatterns = [
    path(
        "subscriptions/",
        SubscriptionListCreateView.as_view(),
        name="alert-subscriptions",
    ),
    path(
        "subscriptions/<int:pk>/",
        SubscriptionDeleteView.as_view(),
        name="alert-subscription-delete",
    ),
    path(
        "unsubscribe/<str:token>/",
        UnsubscribeView.as_view(),
        name="alert-unsubscribe",
    ),
    path(
        "watchlist/",
        WatchlistListCreateView.as_view(),
        name="alert-watchlist",
    ),
    path(
        "watchlist/<int:pk>/",
        WatchlistDeleteView.as_view(),
        name="alert-watchlist-delete",
    ),
    path(
        "inbox/",
        InboxListView.as_view(),
        name="alert-inbox",
    ),
    path(
        "inbox/<int:pk>/read/",
        InboxMarkReadView.as_view(),
        name="alert-inbox-mark-read",
    ),
    path(
        "inbox/mark-all-read/",
        InboxMarkAllReadView.as_view(),
        name="alert-inbox-mark-all-read",
    ),
]
