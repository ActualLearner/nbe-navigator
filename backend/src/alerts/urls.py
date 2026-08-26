from django.urls import path

from .views import SubscriptionDeleteView, SubscriptionListCreateView, UnsubscribeView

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
]
