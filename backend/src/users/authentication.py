"""DRF authentication for access tokens issued by ``users.tokens``."""

from __future__ import annotations

import logging

from rest_framework import authentication
from rest_framework.exceptions import AuthenticationFailed

from users.tokens import InvalidToken, decode_access_token

logger = logging.getLogger("users.authentication")


def _bearer_token(request) -> str | None:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    return header[len("Bearer ") :].strip() or None


class AccessTokenAuthentication(authentication.BaseAuthentication):
    """``Authorization: Bearer <access token>`` → ``request.user``.

    A bad or expired token is a 401 (the client refreshes and retries);
    no header means anonymous, which public endpoints allow.
    """

    def authenticate(self, request):
        token = _bearer_token(request)
        if token is None:
            return None
        return self._user_for(token)

    def _user_for(self, token: str):
        from users.models import User

        try:
            claims = decode_access_token(token)
        except InvalidToken as exc:
            logger.info("Access token rejected: %s", exc)
            raise AuthenticationFailed(
                "Invalid or expired authentication token."
            ) from exc
        user = User.objects.filter(pk=claims["sub"]).first()
        if user is None:
            raise AuthenticationFailed("This account no longer exists.")
        user.touch()
        return (user, token)

    def authenticate_header(self, request):
        return "Bearer"


class OptionalAccessTokenAuthentication(AccessTokenAuthentication):
    """For sign-in endpoints: a stale token must never block signing in.

    The token only identifies a guest whose chats should follow them into
    the account, so an expired or unknown one is simply ignored.
    """

    def authenticate(self, request):
        try:
            return super().authenticate(request)
        except AuthenticationFailed:
            return None
