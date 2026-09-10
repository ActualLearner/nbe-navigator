from django.urls import path

from . import views

urlpatterns = [
    path("", views.CreateOrganizationView.as_view(), name="organization-create"),
    path("me/", views.MyOrganizationView.as_view(), name="organization-me"),
    path("join/", views.JoinOrganizationView.as_view(), name="organization-join"),
    path(
        "code/rotate/",
        views.RotateJoinCodeView.as_view(),
        name="organization-code-rotate",
    ),
    path(
        "code/revoke/",
        views.RevokeJoinCodeView.as_view(),
        name="organization-code-revoke",
    ),
    path(
        "members/remove/",
        views.RemoveMemberView.as_view(),
        name="organization-member-remove",
    ),
    path(
        "leave/",
        views.LeaveOrganizationView.as_view(),
        name="organization-leave",
    ),
]
