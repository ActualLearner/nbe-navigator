"""Own sign-in: guests, emailed codes, passwords, rotation and abuse limits."""

from __future__ import annotations

from datetime import timedelta

import jwt
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from chat.models import ChatSession
from users import tokens
from users.codes import MAX_ATTEMPTS, MAX_SENDS_PER_HOUR
from users.models import EmailCode, RefreshToken, User
from users.tests import create_test_user

STRONG = "correct horse battery staple"


def last_code() -> str:
    return mail.outbox[-1].subject.split()[0]


class AuthApi(TestCase):
    def setUp(self):
        self.client = APIClient()

    def post(self, path, data=None, token=None):
        headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
        return self.client.post(
            f"/api/auth/{path}", data or {}, format="json", **headers
        )

    def account_of(self, access_token):
        return self.client.get(
            "/api/account/", HTTP_AUTHORIZATION=f"Bearer {access_token}"
        )

    def sign_in_with_code(self, email, token=None):
        self.assertEqual(self.post("code/", {"email": email}).status_code, 202)
        return self.post("code/verify/", {"email": email, "code": last_code()}, token)


class GuestTests(AuthApi):
    def test_guest_gets_a_working_session_without_any_account(self):
        response = self.post("guest/")
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["user"]["is_guest"])
        account = self.account_of(response.data["access_token"])
        self.assertEqual(account.status_code, 200)
        self.assertTrue(account.data["is_guest"])

    def test_guests_cannot_change_credentials(self):
        token = self.post("guest/").data["access_token"]
        self.assertEqual(
            self.post("email/", {"email": "g@example.com"}, token).status_code, 403
        )
        self.assertEqual(
            self.post(
                "password/change/", {"current_password": "x", "password": STRONG}, token
            ).status_code,
            403,
        )


class CodeSignInTests(AuthApi):
    def test_code_creates_a_verified_account_once(self):
        first = self.sign_in_with_code("New.Person@Example.com")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.data["user"]["email"], "new.person@example.com")
        self.assertFalse(first.data["user"]["has_password"])
        # The page someone starts on after signing in.
        self.assertEqual(first.data["user"]["preferred_home"], "chat")
        second = self.sign_in_with_code("new.person@example.com")
        self.assertEqual(first.data["user"]["id"], second.data["user"]["id"])
        self.assertEqual(User.objects.filter(is_guest=False).count(), 1)
        self.assertIsNotNone(User.objects.get(is_guest=False).email_verified_at)

    def test_code_email_carries_the_code(self):
        self.post("code/", {"email": "a@example.com"})
        message = mail.outbox[-1]
        self.assertEqual(message.to, ["a@example.com"])
        self.assertIn(last_code(), message.body)
        self.assertRegex(last_code(), r"^\d{6}$")

    def test_wrong_code_spends_an_attempt_until_none_are_left(self):
        self.post("code/", {"email": "a@example.com"})
        code = last_code()
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(MAX_ATTEMPTS):
            response = self.post(
                "code/verify/", {"email": "a@example.com", "code": wrong}
            )
            self.assertEqual(response.data["code"], "invalid_code")
        response = self.post("code/verify/", {"email": "a@example.com", "code": code})
        self.assertEqual(response.status_code, 400)
        self.assertIn("Too many attempts", response.data["detail"])

    def test_code_is_single_use_and_expires(self):
        self.post("code/", {"email": "a@example.com"})
        code = last_code()
        self.assertEqual(
            self.post(
                "code/verify/", {"email": "a@example.com", "code": code}
            ).status_code,
            200,
        )
        self.assertEqual(
            self.post(
                "code/verify/", {"email": "a@example.com", "code": code}
            ).status_code,
            400,
        )

        self.post("code/", {"email": "b@example.com"})
        EmailCode.objects.filter(email="b@example.com").update(
            expires_at=timezone.now()
        )
        expired = self.post(
            "code/verify/", {"email": "b@example.com", "code": last_code()}
        )
        self.assertIn("expired", expired.data["detail"])

    def test_a_new_code_replaces_the_old_one(self):
        self.post("code/", {"email": "a@example.com"})
        old = last_code()
        self.post("code/", {"email": "a@example.com"})
        if old != last_code():
            self.assertEqual(
                self.post(
                    "code/verify/", {"email": "a@example.com", "code": old}
                ).status_code,
                400,
            )
        self.assertEqual(
            self.post(
                "code/verify/", {"email": "a@example.com", "code": last_code()}
            ).status_code,
            200,
        )

    def test_sends_per_address_are_capped(self):
        for _ in range(MAX_SENDS_PER_HOUR):
            self.assertEqual(
                self.post("code/", {"email": "a@example.com"}).status_code, 202
            )
        self.assertEqual(
            self.post("code/", {"email": "a@example.com"}).status_code, 429
        )
        self.assertEqual(len(mail.outbox), MAX_SENDS_PER_HOUR)

    def test_signing_in_never_sets_a_password(self):
        # No endpoint pairs an unproven address with a password, so nobody can
        # pre-register someone else's email with a password they know.
        self.sign_in_with_code("a@example.com")
        self.assertEqual(User.objects.get(email="a@example.com").password, "")


class GuestMergeTests(AuthApi):
    def test_guest_chats_follow_the_guest_into_their_account(self):
        guest = self.post("guest/").data
        guest_user = User.objects.get(public_id=guest["user"]["id"])
        ChatSession.objects.create(user=guest_user, name="Forex question")

        signed_in = self.sign_in_with_code("a@example.com", token=guest["access_token"])

        account = User.objects.get(public_id=signed_in.data["user"]["id"])
        self.assertEqual(
            list(ChatSession.objects.values_list("user", flat=True)), [account.pk]
        )
        self.assertFalse(RefreshToken.objects.filter(user=guest_user).exists())
        self.assertEqual(
            self.post(
                "refresh/", {"refresh_token": guest["refresh_token"]}
            ).status_code,
            401,
        )

    def test_a_stale_token_never_blocks_signing_in(self):
        response = self.sign_in_with_code("a@example.com", token="not-a-real-token")
        self.assertEqual(response.status_code, 200)


class PasswordTests(AuthApi):
    def setUp(self):
        super().setUp()
        self.user = create_test_user("pw@example.com", email_verified_at=timezone.now())

    def reset(self, password=STRONG, code=None):
        self.post("password/forgot/", {"email": "pw@example.com"})
        return self.post(
            "password/reset/",
            {
                "email": "pw@example.com",
                "code": code or last_code(),
                "password": password,
            },
        )

    def test_reset_sets_the_password_and_ends_other_sessions(self):
        old = tokens.start_session(self.user)
        response = self.reset()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["user"]["has_password"])
        self.assertEqual(
            self.post("refresh/", {"refresh_token": old.refresh_token}).status_code, 401
        )
        login = self.post("login/", {"email": "PW@example.com", "password": STRONG})
        self.assertEqual(login.status_code, 200)

    def test_weak_password_is_refused_without_burning_the_code(self):
        self.post("password/forgot/", {"email": "pw@example.com"})
        code = last_code()
        weak = self.post(
            "password/reset/",
            {"email": "pw@example.com", "code": code, "password": "password"},
        )
        self.assertEqual(weak.data["code"], "weak_password")
        ok = self.post(
            "password/reset/",
            {"email": "pw@example.com", "code": code, "password": STRONG},
        )
        self.assertEqual(ok.status_code, 200)

    def test_forgot_password_does_not_reveal_who_has_an_account(self):
        known = self.post("password/forgot/", {"email": "pw@example.com"})
        unknown = self.post("password/forgot/", {"email": "nobody@example.com"})
        self.assertEqual((known.status_code, unknown.status_code), (202, 202))
        self.assertEqual(
            known.data["detail"].replace("pw@", "x@"),
            unknown.data["detail"].replace("nobody@", "x@"),
        )
        self.assertEqual([m.to for m in mail.outbox], [["pw@example.com"]])

    def test_unknown_emails_still_run_the_password_hasher(self):
        from unittest.mock import patch

        from django.contrib.auth import hashers

        with patch(
            "users.auth_views.check_password", wraps=hashers.check_password
        ) as spy:
            self.post("login/", {"email": "nobody@example.com", "password": "x"})
        (_, encoded), _ = spy.call_args
        self.assertTrue(hashers.is_password_usable(encoded))

    def test_reset_answers_unknown_and_known_emails_alike(self):
        for email in ("pw@example.com", "nobody@example.com"):
            for password, code in (("a", "weak_password"), (STRONG, "invalid_code")):
                response = self.post(
                    "password/reset/",
                    {"email": email, "code": "123456", "password": password},
                )
                self.assertEqual(response.status_code, 400, email)
                self.assertEqual(response.data["code"], code, email)

    def test_login_failures_look_identical(self):
        self.reset()
        wrong = self.post("login/", {"email": "pw@example.com", "password": "nope"})
        unknown = self.post(
            "login/", {"email": "nobody@example.com", "password": "nope"}
        )
        self.assertEqual(wrong.status_code, 400)
        self.assertEqual(wrong.data, unknown.data)

    def test_change_requires_the_current_password(self):
        session = self.reset().data
        token = session["access_token"]
        bad = self.post(
            "password/change/",
            {"current_password": "nope", "password": "another strong one 9"},
            token,
        )
        self.assertEqual(bad.status_code, 400)
        good = self.post(
            "password/change/",
            {"current_password": STRONG, "password": "another strong one 9"},
            token,
        )
        self.assertEqual(good.status_code, 200)
        self.assertEqual(
            self.post(
                "refresh/", {"refresh_token": session["refresh_token"]}
            ).status_code,
            401,
        )
        self.assertEqual(
            self.post(
                "refresh/", {"refresh_token": good.data["refresh_token"]}
            ).status_code,
            200,
        )


class EmailChangeTests(AuthApi):
    def test_change_needs_a_code_from_the_new_address(self):
        token = self.sign_in_with_code("old@example.com").data["access_token"]
        create_test_user("taken@example.com")
        self.assertEqual(
            self.post("email/", {"email": "taken@example.com"}, token).data["code"],
            "email_taken",
        )
        self.assertEqual(
            self.post("email/", {"email": "new@example.com"}, token).status_code, 202
        )
        self.assertEqual(mail.outbox[-1].to, ["new@example.com"])
        confirmed = self.post(
            "email/confirm/", {"email": "new@example.com", "code": last_code()}, token
        )
        self.assertEqual(confirmed.data["user"]["email"], "new@example.com")


class TokenTests(AuthApi):
    def setUp(self):
        super().setUp()
        self.user = create_test_user("t@example.com")

    def test_refresh_rotates_and_a_racing_tab_is_not_punished(self):
        first = tokens.start_session(self.user)
        second = self.post("refresh/", {"refresh_token": first.refresh_token})
        self.assertEqual(second.status_code, 200)
        # A second tab presenting the same token moments later: refused, but
        # the family survives, so the first tab's new token keeps working.
        self.assertEqual(
            self.post("refresh/", {"refresh_token": first.refresh_token}).status_code,
            401,
        )
        self.assertEqual(
            self.post(
                "refresh/", {"refresh_token": second.data["refresh_token"]}
            ).status_code,
            200,
        )

    def test_reuse_after_the_grace_window_revokes_the_family(self):
        first = tokens.start_session(self.user)
        second = self.post("refresh/", {"refresh_token": first.refresh_token}).data
        RefreshToken.objects.filter(used_at__isnull=False).update(
            used_at=timezone.now() - timedelta(minutes=5)
        )
        self.assertEqual(
            self.post("refresh/", {"refresh_token": first.refresh_token}).status_code,
            401,
        )
        self.assertEqual(
            self.post(
                "refresh/", {"refresh_token": second["refresh_token"]}
            ).status_code,
            401,
        )

    def test_logout_ends_the_session(self):
        session = tokens.start_session(self.user)
        self.assertEqual(
            self.post("logout/", {"refresh_token": session.refresh_token}).status_code,
            204,
        )
        self.assertEqual(
            self.post("refresh/", {"refresh_token": session.refresh_token}).status_code,
            401,
        )

    def test_expired_tampered_and_foreign_tokens_are_401(self):
        with override_settings(AUTH_ACCESS_TOKEN_SECONDS=-1):
            expired = tokens.issue_access_token(self.user)
        good = tokens.issue_access_token(self.user)
        tampered = good[:-2] + ("AA" if good[-2:] != "AA" else "BB")
        foreign = jwt.encode(
            {
                "sub": str(self.user.pk),
                "exp": 2_000_000_000,
                "iat": 1,
                "aud": tokens.AUDIENCE,
                "iss": tokens.ISSUER,
                "typ": "access",
            },
            "some-other-key",
            algorithm="HS256",
        )
        for token in (expired, tampered, foreign):
            self.assertEqual(self.account_of(token).status_code, 401)
        self.assertEqual(self.account_of(good).status_code, 200)

    def test_deleted_account_tokens_stop_working(self):
        token = tokens.issue_access_token(self.user)
        self.user.delete()
        self.assertEqual(self.account_of(token).status_code, 401)
