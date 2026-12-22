# API Reference

This document describes the HTTP surface implemented by the backend. The
project is NBE Navigator; the conversational assistant is Birr AI.

## Authentication

Product endpoints take an access token issued by `/api/auth/` (design:
[ADR 0003](../adr/0003-own-auth.md)):

```http
Authorization: Bearer <access_token>
```

Access tokens last 15 minutes. A `401` means refresh and retry. Guests are
authenticated too, with a guest token.

The ETL trigger endpoints use a separate operator secret:

```http
X-Sync-Secret: <SYNC_SECRET>
```

## Sign-in

All `POST`, JSON bodies, throttled per IP (`THROTTLE_AUTH`). Every endpoint that
starts a session returns the same payload:

```json
{
  "access_token": "…", "refresh_token": "…", "token_type": "bearer", "expires_in": 900,
  "user": { "id": "<public_id>", "email": "", "is_guest": true, "has_password": false, "full_name": "" }
}
```

A sign-in call that carries a guest's access token moves that guest's chats and
saved documents into the account. An expired or unknown token on these
endpoints is ignored rather than rejected.

| Endpoint | Body | Result |
|----------|------|--------|
| `auth/guest/` | none | `201` session for a new guest (`THROTTLE_AUTH_GUEST`). |
| `auth/code/` | `email` | `202`; emails a 6-digit sign-in code. `429` after 5 codes per address per hour. |
| `auth/code/verify/` | `email`, `code` | Session; creates the account on first use. `400 invalid_code` for wrong, expired or used-up codes (5 attempts). |
| `auth/login/` | `email`, `password` | Session, or `400 invalid_credentials`, identical for unknown emails and code-only accounts. |
| `auth/password/forgot/` | `email` | `202` whether or not the account exists; emails a reset code only if it does. |
| `auth/password/reset/` | `email`, `code`, `password` | Session; sets the password and signs out every other session. `400 weak_password` leaves the code usable. |
| `auth/refresh/` | `refresh_token` | New session (the refresh token rotates). `401 invalid_refresh` when revoked, expired or reused. |
| `auth/logout/` | `refresh_token` | `204`; ends that session. |
| `auth/password/change/` | `current_password`, `password` | Account only. Session; signs out other sessions. |
| `auth/email/` | `email` | Account only. `202`; emails a code to the new address. `400 email_taken`. |
| `auth/email/confirm/` | `email`, `code` | Account only. Session with the new email. |

## Health

### `GET /api/health/`

Auth: none.

Returns:

```json
{ "status": "ok" }
```

## Account

### `GET /api/account/`

Returns the signed-in user's profile: `email`, `is_guest`, `has_password`,
`full_name`, `organization`, `role`, `preferred_home`, account stats, and
`answers`, today's allowance: `{ "limit": 10, "remaining": 7, "resets_at": "<ISO>" }`
(`null` when unlimited).

Auth: bearer token.

### `PATCH /api/account/`

Updates local account profile fields. Supported writable fields are
`full_name`, `organization`, `role`, and `preferred_home`. `preferred_home` must
be `chat` or `documents`. Email and password changes go through the sign-in
endpoints above.

Auth: bearer token.

## Documents

### `GET /api/documents/`

Lists documents. This is the canonical document index endpoint used by the
frontend.

Auth: bearer token.

Query parameters:

| Parameter | Values |
|-----------|--------|
| `q` | Full-text search over title, filename, category, summary and the document's text. Every word must match, in any order; the last one may be half typed. |
| `category` | Exact category value; comma-separated values multi-select. |
| `source` | Source slug (e.g. `nbe`); comma-separated slugs (`nbe,esx`) multi-select (#76). Unknown slugs match nothing. |
| `embedded` | `true` or `false`. |
| `has_summary` | `true` or `false`. |
| `saved` | `true` or `false`, scoped to the authenticated user. |
| `file_type` / `document_type` | `pdf`, `doc`, `docx`, `xls`, `xlsx`, `csv`, `zip`, `html`, or `other`. |
| `recent` | `week`, `month`, or `quarter`, based on discovery date. |
| `year_from` | Minimum upload year. |
| `year_to` | Maximum upload year. |
| `sort` | `relevance` (the default with `q`: title matches newest first, then text by relevance), `-created_at` (the default without), `created_at`, `-upload_year`, `upload_year`, `title`, `-title`, `category`, `-category`, `filename`, `-filename`. |
| `page` | Page number. |
| `page_size` | Page size, capped by the paginator. |

Response includes pagination metadata, filtered results, available categories,
available file types, a `sources` facet (slug, name, and document count per
institution, computed excluding the source filter itself), the filtered
upload-year range, embedded counts, document stats, richer computed metadata,
and whether each row is saved by the current user. Each result row carries its
institution as `source_slug` / `source_name` (#76). `status` is `draft`, or `replaced` or
`amended` when a later law in the library says so, else empty: that is not proof that a
law applies. `found_in_text` is true for a search result that matched in its text and not
in its title. `original_title` is the institution's Amharic title when `title` is an
automatic translation of it, else empty.

Legacy compatibility: `GET /api/` currently serves the same document index.

### `GET /api/documents/categories/`

Categories grouped by source for the filter UI (#76): one group per Source
that has indexable documents, each carrying that source's category counts
over the whole public index. HTML-page documents are never included.

Auth: public (anonymous-friendly).

### `GET /api/documents/status/`

Auth: none. Cached for a minute. How fresh the library is and how much of it can be
searched, in total and per active source:

```json
{
  "last_checked_at": "2026-12-22T07:03:00Z", "documents": 985, "searchable": 164,
  "sources": [{ "slug": "nbe", "name": "National Bank of Ethiopia", "last_checked_at": "…", "documents": 555, "searchable": 158 }]
}
```

`last_checked_at` is the end of the last run that found the source's listings. A run
during an outage, or one that only embedded, doesn't count.

### `GET /feed.xml`

Auth: none. Cached for 15 minutes. RSS 2.0 with the 50 newest library documents. Readers
use the site's address, `https://birrai.tech/feed.xml`, which `frontend/vercel.json`
rewrites to the API. `pubDate` is when the library found the document.

### `GET /api/documents/<document_id>/`

Fetches one document metadata record.

Auth: bearer token.

Optional query parameters:

| Parameter | Values |
|-----------|--------|
| `include_markdown` | `true` to include `extracted_markdown`. |

Besides the list fields it returns `law`, with `draft` and the lists `replaced_by`, `amended_by`,
`replaces` and `amends`. Each entry is `{id, title, reference}` of a law in the library.

Legacy compatibility: `GET /api/<document_id>/` currently serves the same
document detail record.

### `GET /api/documents/saved/`

Lists documents saved by the authenticated user. Response shape matches the
paginated document index response.

Auth: bearer token.

### `POST /api/documents/<document_id>/save/`

Saves a document for the authenticated user. The operation is idempotent.
Returns the document metadata with `saved_by_current_user: true`.

Auth: bearer token.

### `DELETE /api/documents/<document_id>/save/`

Removes a saved document for the authenticated user. The operation is
idempotent. Returns the document metadata with `saved_by_current_user: false`.

Auth: bearer token.

## Alerts

Auth: bearer token, except the unsubscribe link.

| Route | What it does |
|---|---|
| `GET`, `POST /api/alerts/subscriptions/` | Email alerts for new documents. `{"source": "nbe"}`, or `null` for every source. |
| `DELETE /api/alerts/subscriptions/<id>/` | Ends one. |
| `GET`, `POST /api/alerts/watchlist/` | Followed laws. `{"document_id": 12}`. Followers get an email when a later law replaces or amends it. |
| `DELETE /api/alerts/watchlist/<id>/` | Stops following. The document detail gives this id as `follow_id`, and `can_follow` for laws still in force. |
| `GET /api/alerts/inbox/` | What was sent, newest first. `unread=true`, `before=<id>` for the next page. `changed_law_title` names the followed law. |
| `PATCH /api/alerts/inbox/<id>/read/` | Marks one read, or unread with `{"unread": true}`. |
| `POST /api/alerts/inbox/mark-all-read/` | Marks everything read. |
| `GET /api/alerts/unsubscribe/<token>/` | The page behind the link in every email. Changes nothing. |
| `POST /api/alerts/unsubscribe/<token>/` | With `List-Unsubscribe=One-Click`: ends every subscription and followed law of that person. |

## Chat

Chat routes are also mounted under `/api/`.

### `GET /api/sessions/`

Lists chat sessions for the authenticated user.

### `POST /api/sessions/`

Creates a chat session for the authenticated user.

### `GET /api/sessions/<uuid:pk>/`

Retrieves a session and its messages. Sessions are scoped to `request.user`.

### `PATCH /api/sessions/<uuid:pk>/`

Updates session fields supported by the serializer, such as the session name.

### `DELETE /api/sessions/<uuid:pk>/`

Deletes a session owned by the authenticated user.

### `GET /api/sessions/<uuid:session_id>/messages/`

Lists messages in a session owned by the authenticated user.

### `DELETE /api/sessions/<uuid:session_id>/messages/<int:pk>/`

Deletes one message in a session owned by the authenticated user.

### `POST /api/sessions/<uuid:session_id>/messages/ask/`

Sends a user message to Birr AI.

Auth: bearer token.

Body:

```json
{ "content": "What is the minimum capital requirement?" }
```

Behavior:

1. Validate the message.
2. Ensure the session belongs to the authenticated user.
3. Spend one answer from the day's allowance, or answer `429` before any work
   (nothing is saved).
4. Persist the human message.
5. Run the RAG chain.
6. Stream server-sent events as the answer is generated.
7. Persist the AI message. The final `done` event carries source URLs,
   citations and `answers` (today's allowance after this answer, as on
   `/api/account/`).

If the answer fails (setup `503`, or an `error` event mid-stream), the answer
is refunded. The question stays saved, and asking the same question again
answers it instead of adding a second copy.

A greeting or a thank-you gets a fixed reply: nothing is searched, no sources
are listed, and the answer is refunded.

Response content type: `text/event-stream`. Each event is one `data:` line of
JSON:

- `{"token": "..."}`: raw answer text as the model writes it. It can still
  contain citation numbers that are later renumbered or dropped, the
  `<n>title</n>` tag and `<<documents:...>>` markers.
- `{"restart": true}`: the model broke off and the next one answers from the start.
  Clients clear the text streamed so far.
- The final event has `"done": true` and the stored message's fields (`id`,
  `session`, `role`, `content`, `source_urls`, `citations`, `feedback`,
  `created_at`)
  plus `documents`, `question_id` (the stored question), `session_name` and
  `answers`. Its `content` is the corrected answer, and clients replace the
  streamed text with it.
  `documents` is the one list to show under the answer: the cited documents
  in the order of their numbers, then the matching ones the model picked (all
  matches if it cited and picked none). Reopening the chat returns the same list.
- `{"error": "...", "user_message": "..."}` if the answer fails mid-stream.

#### Citations

The model is given the retrieved excerpts numbered `[1]..[k]` and cites them
inline. Code then maps every marker to the excerpt it names. Cited excerpts
are renumbered `1..m` in order of first appearance, and markers that name no
excerpt are removed. The final `content` therefore holds only canonical
markers (`[1]`, `[1][2]`), and each one has exactly one entry in `citations`:

```json
"citations": [
  {
    "n": 1,
    "document_id": 42,
    "title": "Capital Adequacy Directive",
    "source_url": "https://nbe.gov.et/files/capital.pdf",
    "page": 4,
    "page_end": null
  }
]
```

| Field | Notes |
|-------|-------|
| `n` | The marker number in `content`. |
| `document_id` | The `Document` behind `source_url`, or `null` if no row matches. |
| `title` | The document title, falling back to the chunk's stored title or filename. |
| `source_url` | The official URL. |
| `page`, `page_end` | 1-based pages from the chunk, or `null` when unknown. `page_end` is set only when the excerpt runs onto a later page. |

Excerpts at the same place (same URL and pages) share one number. Brackets
inside code or link text, and bracketed numbers of four or more digits, are
not citations. `citations` is `[]` for answers built from structured document
facts, for answers that cite nothing, and for messages stored before
citations existed. Clients show those with `source_urls` instead.

`source_urls` lists the documents the answer is about: matched documents
first, then cited ones. Excerpts that were searched but not cited are left out.

Answers built from document facts ("What are the newest directives?") have only
the headline in `content`. The documents themselves are in `documents`, and
session detail returns the same `documents` on each message, so a reopened chat
looks as it did.

Message lists and session detail return the same `citations` field on each
message.

`429` bodies carry `detail`, `user_message`, `code` and `reset_at`:

| `code` | When |
|--------|------|
| `guest_quota_exhausted` | A guest used today's answers, or guests on their network did. The fix is signing in. |
| `rate_limited_daily` | An account used today's answers. |
| `rate_limited_burst` | Too many questions in one minute. |

## ETL Operator Endpoints

These endpoints are synchronous manual triggers. The nightly production path is
the GitHub Actions workflow that runs `python src/manage.py sync_docs --all`.

### `POST /api/etl/harvest/`

Auth: `X-Sync-Secret`.

Runs harvest and extraction for all active source connectors. Returns a JSON
summary per source with pages visited, documents created, and errors.

### `POST /api/etl/embed/`

Auth: `X-Sync-Secret`.

Runs embedding for documents that have Markdown but are not embedded, then runs
summary generation for embedded documents with no summary.

Returns counts for embedded documents, embed errors, summaries created, and
summary errors.

## Management Commands

Important operator commands:

```bash
python src/manage.py sync_docs --all --trigger scheduler
python src/manage.py sync_docs --source nbe --stage harvest
python src/manage.py sync_docs --source nbe --stage embed
python src/manage.py init_vector_store
```

`sync_docs` is the canonical ETL entry point; `--stage harvest|embed|summarize|all`
selects pipeline stages and `--trigger scheduler|manual|cli` records how the run
was invoked. Every invocation writes one `HarvestRun` per source, inspectable in
the Django admin. `init_vector_store` creates the pgvector table when
provisioning a database.
