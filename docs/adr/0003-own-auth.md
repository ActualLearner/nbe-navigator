# ADR 0003: Own sign-in instead of Supabase Auth

Status: accepted (2026-12-21).

## Context

Supabase provided both the database and sign-in. In December 2026 the database's
egress overran the free quota, and Supabase restricted the whole project: sign-in
returned HTTP 402 and nobody, guests included, could chat. Guests depended on
Supabase anonymous sign-in, so even the no-account path was down.

Only email features were in use: password sign-in, sign-up with confirmation,
reset, email links, and anonymous guests. There were 21 user rows, 3 with an
email. The database is moving to Heroku Postgres; keeping Supabase for sign-in
alone would leave a second vendor whose free project pauses after 7 idle days.
The owner approved leaving Supabase completely.

## Decision

The Django backend owns sign-in (`users.tokens`, `users.codes`,
`users.auth_views`):

- **Proof of an address is a 6-digit emailed code.** Codes sign in, create the
  account on first use, reset passwords and confirm email changes. They are
  stored as HMACs, expire in 10 minutes, allow 5 attempts, and are capped at 5
  sends per address per hour.
- **Passwords are optional**, and only ever set together with a fresh reset code
  or the current password. Sign-up takes no password, so nobody can
  pre-register someone else's address with a password they know.
- **Tokens:** 15-minute HS256 access JWTs, plus opaque refresh tokens stored as
  SHA-256 hashes and rotated on every use. Reusing a rotated token revokes its
  family, after a 30-second grace window for tabs refreshing at once.
- **Guests are backend-issued identities.** Signing in from a guest session
  moves the guest's chats and saved documents into the account. This replaces
  the #144 transfer-token handshake.
- Endpoints that take an email answer identically whether or not an account
  exists. Login failures look the same for unknown emails, wrong passwords and
  code-only accounts.
- Email goes through Resend SMTP (`EMAIL_HOST_PASSWORD`).

## Consequences

- No third-party auth dependency or keys; the frontend no longer ships
  `@supabase/supabase-js`.
- Existing accounts keep their rows and chats (`users.0005`). Supabase never
  shared password hashes, so their owners sign in once with an emailed code,
  then can set a password.
- Everyone signed in under Supabase is signed out at deploy.
- Social sign-in (Google) is not built. Adding it means verifying Google ID
  tokens in a new endpoint that issues the same session; nothing else changes.
  Phone/SMS codes are not planned: SMS costs money per message with every
  provider.
