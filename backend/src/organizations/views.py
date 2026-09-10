"""Organization membership foundation API (#145, prd-v2 §8)."""

from __future__ import annotations

from django.db import IntegrityError
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .models import Membership


def _membership_payload(membership: Membership, *, include_code: bool) -> dict:
    org = membership.org
    payload = {
        "org": {"id": org.pk, "name": org.name, "join_enabled": org.join_enabled},
        "role": membership.role,
    }
    if include_code:
        payload["org"]["join_code"] = org.join_code
    return payload


class MyOrganizationView(APIView):
    """The caller's membership (org name + role); managers also get the code."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        membership = services.my_membership(request.user)
        if membership is None:
            return Response({"org": None, "role": None})
        return Response(
            _membership_payload(membership, include_code=membership.can_manage)
        )


class CreateOrganizationView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            services.create_organization(request.user, request.data.get("name"))
        except services.StateError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        membership = services.my_membership(request.user)
        return Response(
            _membership_payload(membership, include_code=True),
            status=status.HTTP_201_CREATED,
        )


class JoinOrganizationView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            services.join_organization(request.user, request.data.get("code"))
        except services.StateError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        membership = services.my_membership(request.user)
        return Response(_membership_payload(membership, include_code=False))


class RotateJoinCodeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        membership = services.my_membership(request.user)
        if membership is None:
            return Response(
                {"detail": "Only owners and admins can manage the organization."},
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            code = services.rotate_join_code(request.user, membership.org)
        except services.PermissionDenied as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        return Response({"join_code": code, "join_enabled": True})


class RevokeJoinCodeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        membership = services.my_membership(request.user)
        if membership is None:
            return Response(
                {"detail": "Only owners and admins can manage the organization."},
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            services.revoke_join_code(request.user, membership.org)
        except services.PermissionDenied as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        return Response({"join_enabled": False})


class RemoveMemberView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        membership = services.my_membership(request.user)
        if membership is None:
            return Response(
                {"detail": "Only owners and admins can manage the organization."},
                status=status.HTTP_403_FORBIDDEN,
            )
        target_user_id = request.data.get("user_id")
        if not isinstance(target_user_id, int):
            return Response(
                {"detail": "user_id is required."}, status=status.HTTP_400_BAD_REQUEST
            )
        try:
            services.remove_member(request.user, membership.org, target_user_id)
        except services.PermissionDenied as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except services.StateError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except IntegrityError:
            return Response(
                {"detail": "Could not remove that member."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({"detail": "Member removed."})


class LeaveOrganizationView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        membership = services.my_membership(request.user)
        if membership is None:
            return Response(
                {"detail": "You are not in an organization."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            services.leave_organization(request.user, membership.org)
        except services.PermissionDenied as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except services.StateError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": "You have left the organization."})
