import logging
from typing import Any

import jwt
import requests
from django.conf import settings
from jwt import PyJWKClient
from rest_framework import authentication
from rest_framework.exceptions import AuthenticationFailed

logger = logging.getLogger("users.authentication")

_jwks_client: PyJWKClient | None = None

# Sentinel distinguishing "the JWKS path definitively rejected this token"
# (expired, bad signature, wrong audience…) from "JWKS could not judge it"
# (no matching key / JWKS unreachable). Only the latter may fall back to the
# Supabase Auth API — otherwise every garbage or expired token triggers an
# outbound HTTP call, which is both a request-amplification vector and a
# worker-thread hog.
_REJECTED = object()


def _get_jwks_client() -> PyJWKClient:
    global _jwks_client
    if _jwks_client is None:
        jwks_url = settings.SUPABASE_URL.rstrip("/") + "/auth/v1/.well-known/jwks.json"
        _jwks_client = PyJWKClient(jwks_url, cache_keys=True, lifespan=300, timeout=5)
    return _jwks_client


def _extract_token(request) -> str | None:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    token = header[len("Bearer ") :].strip()
    return token or None


def _email_from_user_payload(payload: dict[str, Any]) -> str:
    return str(
        payload.get("email") or payload.get("user_metadata", {}).get("email") or ""
    )


def _decode_token_with_jwks(token: str) -> dict | object | None:
    """Verify a token against Supabase's JWKS.

    Returns the claims dict on success, ``None`` when JWKS could not judge the
    token (no matching key / endpoint unavailable — the shared-secret legacy
    case), or ``_REJECTED`` when the token was cryptographically examined and
    definitively refused.
    """
    if not settings.SUPABASE_URL:
        return None

    try:
        client = _get_jwks_client()
        signing_key = client.get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256", "RS256"],
            audience="authenticated",
            issuer=settings.SUPABASE_URL.rstrip("/") + "/auth/v1",
            options={"require": ["sub", "exp", "aud", "iss"]},
        )
    except jwt.PyJWKClientError as exc:
        logger.info("Supabase JWKS verification unavailable: %s", exc)
        return None
    except jwt.ExpiredSignatureError:
        logger.warning("JWT rejected: token has expired")
    except jwt.InvalidAudienceError:
        logger.warning("JWT rejected: invalid audience claim")
    except jwt.InvalidIssuerError:
        logger.warning("JWT rejected: invalid issuer claim")
    except jwt.MissingRequiredClaimError as exc:
        logger.warning("JWT rejected: missing required claim — %s", exc)
    except jwt.InvalidTokenError as exc:
        logger.warning("JWT rejected by JWKS: %s", type(exc).__name__)
    return _REJECTED


def _decode_token_with_supabase_auth(token: str) -> dict | None:
    """Validate legacy/shared-secret tokens through Supabase Auth's user API.

    Current Supabase projects can use asymmetric JWT signing and JWKS. Older
    projects may still use a shared JWT secret, where JWKS has no key. Calling
    /auth/v1/user with the anon key lets Supabase validate either case without
    storing the project JWT secret in this app.
    """
    if not settings.SUPABASE_URL or not settings.SUPABASE_ANON_KEY:
        return None

    url = settings.SUPABASE_URL.rstrip("/") + "/auth/v1/user"
    try:
        response = requests.get(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "apikey": settings.SUPABASE_ANON_KEY,
            },
            timeout=8,
        )
    except requests.RequestException as exc:
        logger.warning("Supabase Auth validation failed: %s", exc)
        return None

    if response.status_code != 200:
        logger.warning(
            "Supabase Auth rejected token with status %s", response.status_code
        )
        return None

    payload = response.json()
    user_id = payload.get("id") or payload.get("sub")
    if not user_id:
        logger.warning("Supabase Auth response did not include a user id")
        return None

    return {
        "sub": str(user_id),
        "email": _email_from_user_payload(payload),
        "aud": payload.get("aud", "authenticated"),
        "is_anonymous": bool(payload.get("is_anonymous", False)),
    }


def _decode_token(token: str) -> dict | None:
    decoded = _decode_token_with_jwks(token)
    if decoded is _REJECTED:
        # Definitive cryptographic rejection — do NOT consult Supabase Auth,
        # which would turn every bad token into an outbound HTTP request.
        return None
    if decoded is not None:
        return decoded
    return _decode_token_with_supabase_auth(token)


class SupabaseJWTAuthentication(authentication.BaseAuthentication):
    def authenticate(self, request):
        from users.models import User

        token = _extract_token(request)
        if not token:
            return None

        claims = _decode_token(token)
        if claims is None:
            raise AuthenticationFailed("Invalid or expired authentication token.")

        try:
            user = User.get_or_create_from_claims(claims)
            # Supabase anonymous (guest) sessions carry is_anonymous=true in
            # the JWT. Stashed per-request on the instance — the DB row itself
            # is identical for guests and signed-in users; the claim is the
            # only signal (used by guest-quota enforcement, issue #133).
            user.auth_is_anonymous = bool(claims.get("is_anonymous", False))
            return (user, token)
        except Exception as exc:
            logger.exception(
                "Failed to upsert user from JWT claims (sub=%s)",
                claims.get("sub", "unknown"),
            )
            raise AuthenticationFailed(
                "An error occurred during authentication. Please try again."
            ) from exc

    def authenticate_header(self, request):
        return "Bearer"
