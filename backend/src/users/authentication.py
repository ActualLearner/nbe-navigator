import logging

import jwt
from asgiref.sync import sync_to_async
from jwt import PyJWKClient
from django.conf import settings
from rest_framework import authentication
from rest_framework.exceptions import AuthenticationFailed

logger = logging.getLogger("users.authentication")

_jwks_client: PyJWKClient | None = None


def _get_jwks_client() -> PyJWKClient:
    global _jwks_client
    if _jwks_client is None:
        jwks_url = settings.SUPABASE_URL.rstrip("/") + "/auth/v1/.well-known/jwks.json"
        _jwks_client = PyJWKClient(jwks_url, cache_keys=True, lifespan=300)
    return _jwks_client


def _extract_token(request) -> str | None:
    header = request.headers.get("Authorization", "")
    if header.startswith("Bearer "):
        token = header[len("Bearer ") :]
        return token if token else None
    return None


def _decode_token(token: str) -> dict | None:
    try:
        client = _get_jwks_client()
        signing_key = client.get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256", "RS256"],
            audience="authenticated",
            options={"require": ["sub", "exp", "aud"]},
        )
    except jwt.ExpiredSignatureError:
        logger.warning("JWT rejected: token has expired")
    except jwt.InvalidAudienceError:
        logger.warning("JWT rejected: invalid audience claim")
    except jwt.MissingRequiredClaimError as exc:
        logger.warning("JWT rejected: missing required claim — %s", exc)
    except jwt.PyJWKClientError as exc:
        logger.warning("JWT rejected: JWKS error — %s", exc)
    except jwt.InvalidTokenError as exc:
        logger.warning("JWT rejected: %s", type(exc).__name__)
    return None


class SupabaseJWTAuthentication(authentication.BaseAuthentication):

    def authenticate(self, request):
        """Sync path — used by standard DRF ViewSets (SessionViewSet, MessageViewSet)."""
        from users.models import User

        token = _extract_token(request)
        if not token:
            return None

        claims = _decode_token(token)
        if claims is None:
            raise AuthenticationFailed("Invalid or expired authentication token.")

        try:
            user = User.get_or_create_from_claims(claims)
            return (user, token)
        except Exception:
            logger.exception(
                "Failed to upsert user from JWT claims (sub=%s)",
                claims.get("sub", "unknown"),
            )
            raise AuthenticationFailed(
                "An error occurred during authentication. Please try again."
            )

    async def authenticate_async(self, request):
        """Async path — used by AsyncAPIView (ChatEndpoint)."""
        from users.models import User

        token = _extract_token(request)
        if not token:
            return None

        claims = _decode_token(token)
        if claims is None:
            raise AuthenticationFailed("Invalid or expired authentication token.")

        try:
            user = await sync_to_async(User.get_or_create_from_claims)(claims)
            return (user, token)
        except Exception:
            logger.exception(
                "Failed to upsert user from JWT claims (sub=%s)",
                claims.get("sub", "unknown"),
            )
            raise AuthenticationFailed(
                "An error occurred during authentication. Please try again."
            )

    def authenticate_header(self, request):
        return "Bearer"
