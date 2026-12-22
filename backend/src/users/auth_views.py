"""Sign-in endpoints: guests, emailed codes, passwords, refresh and sign-out.

Accounts are proven by email codes. Passwords are optional and only ever set
together with a fresh code (reset) or the current password (change), so
nobody can pre-register someone else's address with a password they know.
Endpoints that take an email answer the same way whether or not an account
exists, so they cannot be used to discover who has an account.
"""

from __future__ import annotations

import logging
from functools import cache

from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from users import tokens
from users.authentication import OptionalAccessTokenAuthentication
from users.codes import CodeError, TooManyCodes, consume_code, send_code
from users.merge import merge_guest_into
from users.models import EmailCode, User, normalize_email

logger = logging.getLogger("users.auth")


@cache
def _dummy_hash() -> str:
    """A real hash to check against when no account matches, so a wrong email
    costs the same time as a wrong password. (``make_password(None)`` would
    not do: unusable hashes are rejected without running the hasher.)"""
    return make_password("timing-equalizer")


CODE_SENT = "We sent a 6-digit code to {email}. It expires in 10 minutes."
BAD_LOGIN = "Email or password is incorrect."
SEND_FAILED = "We couldn't send the email just now. Please try again in a minute."


class EmailSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)


class CodeSerializer(EmailSerializer):
    code = serializers.CharField(max_length=12)


class LoginSerializer(EmailSerializer):
    password = serializers.CharField(max_length=256, trim_whitespace=False)


class ResetSerializer(CodeSerializer):
    password = serializers.CharField(max_length=256, trim_whitespace=False)


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(max_length=256, trim_whitespace=False)
    password = serializers.CharField(max_length=256, trim_whitespace=False)


class RefreshSerializer(serializers.Serializer):
    refresh_token = serializers.CharField(max_length=256)


def _valid(serializer_class, request) -> dict:
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def _error(message: str, code: str, http_status=status.HTTP_400_BAD_REQUEST):
    return Response(
        {"detail": message, "user_message": message, "code": code}, status=http_status
    )


def _password_problems(password: str, user: User) -> str | None:
    try:
        validate_password(password, user)  # type: ignore[arg-type]  # stubs assume auth.User
    except DjangoValidationError as exc:
        return " ".join(exc.messages)
    return None


def _account_for(email: str) -> User | None:
    return User.objects.filter(
        is_guest=False, email__iexact=normalize_email(email)
    ).first()


def _send(
    email: str, purpose: EmailCode.Purpose, *, user: User | None = None
) -> Response | None:
    """Send a code; returns an error response, or None when it went out."""
    try:
        send_code(email, purpose, user=user)
    except TooManyCodes:
        return _error(
            "Too many codes were sent to this address. Try again in an hour.",
            "too_many_codes",
            status.HTTP_429_TOO_MANY_REQUESTS,
        )
    except Exception:
        logger.exception("Sending a %s code failed", purpose)
        return _error(SEND_FAILED, "email_failed", status.HTTP_503_SERVICE_UNAVAILABLE)
    return None


class AuthView(APIView):
    authentication_classes = [OptionalAccessTokenAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def signed_in(self, request, account: User) -> Response:
        """Start a session for ``account``, bringing a guest's chats along."""
        current = request.user
        if getattr(current, "is_guest", False):
            moved = merge_guest_into(current, account)
            if moved:
                logger.info("Moved %s guest chats into account %s", moved, account.pk)
        return Response(tokens.start_session(account).as_payload())


class GuestView(AuthView):
    """Start a guest identity: chat works before any account exists."""

    throttle_scope = "auth_guest"

    def post(self, request):
        guest = User.objects.create(is_guest=True)
        return Response(
            tokens.start_session(guest).as_payload(), status=status.HTTP_201_CREATED
        )


class RequestCodeView(AuthView):
    """Email a sign-in code. Entering it signs in, creating the account if new."""

    def post(self, request):
        email = normalize_email(_valid(EmailSerializer, request)["email"])
        failure = _send(email, EmailCode.Purpose.SIGN_IN)
        if failure:
            return failure
        message = CODE_SENT.format(email=email)
        return Response({"detail": message, "user_message": message}, status=202)


class VerifyCodeView(AuthView):
    def post(self, request):
        data = _valid(CodeSerializer, request)
        email = normalize_email(data["email"])
        try:
            consume_code(email, EmailCode.Purpose.SIGN_IN, data["code"])
        except CodeError as exc:
            return _error(str(exc), "invalid_code")
        account = _account_for(email)
        if account is None:
            try:
                with transaction.atomic():
                    account = User.objects.create(
                        email=email, email_verified_at=timezone.now()
                    )
            except IntegrityError:  # created concurrently by a second tab
                account = _account_for(email)
                if account is None:
                    raise
        elif account.email_verified_at is None:
            account.email_verified_at = timezone.now()
            account.save(update_fields=["email_verified_at"])
        return self.signed_in(request, account)


class LoginView(AuthView):
    def post(self, request):
        data = _valid(LoginSerializer, request)
        account = _account_for(data["email"])
        if account is None or not account.password:
            check_password(data["password"], _dummy_hash())
            return _error(BAD_LOGIN, "invalid_credentials")
        if not account.check_password(data["password"]):
            return _error(BAD_LOGIN, "invalid_credentials")
        return self.signed_in(request, account)


class ForgotPasswordView(AuthView):
    def post(self, request):
        email = normalize_email(_valid(EmailSerializer, request)["email"])
        account = _account_for(email)
        if account is not None:
            failure = _send(email, EmailCode.Purpose.RESET, user=account)
            if failure and failure.status_code != status.HTTP_429_TOO_MANY_REQUESTS:
                return failure
        # Same answer either way: this must not reveal who has an account.
        message = CODE_SENT.format(email=email)
        return Response({"detail": message, "user_message": message}, status=202)


class ResetPasswordView(AuthView):
    def post(self, request):
        data = _valid(ResetSerializer, request)
        email = normalize_email(data["email"])
        account = _account_for(email)
        # Checked before the code, so a weak password doesn't burn it, and for
        # unknown emails too, so the answer doesn't reveal who has an account.
        problem = _password_problems(data["password"], account or User(email=email))
        if problem:
            return _error(problem, "weak_password")
        if account is None:
            return _error("That code has expired. Request a new one.", "invalid_code")
        try:
            consume_code(
                account.email, EmailCode.Purpose.RESET, data["code"], user=account
            )
        except CodeError as exc:
            return _error(str(exc), "invalid_code")
        account.set_password(data["password"])
        account.email_verified_at = account.email_verified_at or timezone.now()
        account.save(update_fields=["password", "email_verified_at"])
        tokens.revoke_all(account)
        return self.signed_in(request, account)


class RefreshView(AuthView):
    def post(self, request):
        raw = _valid(RefreshSerializer, request)["refresh_token"]
        try:
            session = tokens.rotate(raw)
        except tokens.InvalidToken:
            return _error(
                "Your session has ended. Please sign in again.",
                "invalid_refresh",
                status.HTTP_401_UNAUTHORIZED,
            )
        return Response(session.as_payload())


class LogoutView(AuthView):
    def post(self, request):
        tokens.revoke_family(_valid(RefreshSerializer, request)["refresh_token"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class AccountAuthView(APIView):
    """Changes to a signed-in (non-guest) account's credentials."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.user.is_guest:
            self.permission_denied(request, message="Sign in to an account first.")


class ChangePasswordView(AccountAuthView):
    def post(self, request):
        data = _valid(ChangePasswordSerializer, request)
        account = request.user
        if not account.check_password(data["current_password"]):
            return _error("Your current password is incorrect.", "invalid_credentials")
        problem = _password_problems(data["password"], account)
        if problem:
            return _error(problem, "weak_password")
        account.set_password(data["password"])
        account.save(update_fields=["password"])
        tokens.revoke_all(account)  # sign out other devices; this one gets a new pair
        return Response(tokens.start_session(account).as_payload())


class ChangeEmailView(AccountAuthView):
    def post(self, request):
        email = normalize_email(_valid(EmailSerializer, request)["email"])
        if email == normalize_email(request.user.email):
            return _error("That is already your email.", "same_email")
        if _account_for(email) is not None:
            return _error(
                "That email is already used by another account.", "email_taken"
            )
        failure = _send(email, EmailCode.Purpose.CHANGE_EMAIL, user=request.user)
        if failure:
            return failure
        message = CODE_SENT.format(email=email)
        return Response({"detail": message, "user_message": message}, status=202)


class ConfirmEmailView(AccountAuthView):
    def post(self, request):
        data = _valid(CodeSerializer, request)
        email = normalize_email(data["email"])
        account = request.user
        try:
            consume_code(
                email, EmailCode.Purpose.CHANGE_EMAIL, data["code"], user=account
            )
        except CodeError as exc:
            return _error(str(exc), "invalid_code")
        account.email = email
        account.email_verified_at = timezone.now()
        try:
            with transaction.atomic():
                account.save(update_fields=["email", "email_verified_at"])
        except IntegrityError:
            return _error(
                "That email is already used by another account.", "email_taken"
            )
        return Response(tokens.start_session(account).as_payload())
