# API Contract

**Base URL:** `http://localhost:8000/api`  
**Format:** All requests and responses are `application/json`.  
**Authentication:** None (Phase 1). Token-based auth planned for Phase 4 (multi-tenancy).

---

## Resources

### Session

Represents a conversation thread. A session groups messages together and provides the memory context for the RAG chain.

```json
{
  "id": 1,
  "created_at": "2026-04-09T19:00:00Z",
  "message_count": 6
}
```

### Message

Represents a single turn in a conversation. `role` is either `"human"` or `"ai"`.

```json
{
  "id": 1,
  "session": 1,
  "role": "human",
  "content": "What is the FX limit for payment institutions?",
  "created_at": "2026-04-09T19:01:00Z"
}
```

---

## Endpoints

### Sessions

#### `POST /api/sessions/`

Create a new chat session.

**Request body:** none

**Response `201 Created`:**

```json
{
  "id": 1,
  "created_at": "2026-04-09T19:00:00Z",
  "message_count": 0
}
```

---

#### `GET /api/sessions/`

List all sessions, most recent first.

**Response `200 OK`:**

```json
[
  {
    "id": 2,
    "created_at": "2026-04-09T20:00:00Z",
    "message_count": 3
  },
  {
    "id": 1,
    "created_at": "2026-04-09T19:00:00Z",
    "message_count": 6
  }
]
```

---

#### `GET /api/sessions/{id}/`

Retrieve a session with its full message history. Used by a frontend to restore a conversation on load.

**Response `200 OK`:**

```json
{
  "id": 1,
  "created_at": "2026-04-09T19:00:00Z",
  "message_count": 2,
  "messages": [
    {
      "id": 1,
      "session": 1,
      "role": "human",
      "content": "What is the FX limit for payment institutions?",
      "created_at": "2026-04-09T19:01:00Z"
    },
    {
      "id": 2,
      "session": 1,
      "role": "ai",
      "content": "According to NBE Directive FXD/04/2026, the limit is...",
      "created_at": "2026-04-09T19:01:03Z"
    }
  ]
}
```

**Response `404 Not Found`:**

```json
{ "detail": "Not found." }
```

---

#### `DELETE /api/sessions/{id}/`

Delete a session and all its messages, including LangChain's internal `chat_message_history` records.

**Response `204 No Content`**

**Response `404 Not Found`:**

```json
{ "detail": "Not found." }
```

---

### Messages

#### `POST /api/sessions/{id}/messages/`

Send a message to a session. Triggers the full RAG pipeline and returns the AI response.

**Request body:**

```json
{
  "content": "What is the FX limit for payment institutions?"
}
```

**Response `201 Created`:**

```json
{
  "id": 2,
  "session": 1,
  "role": "ai",
  "content": "According to NBE Directive FXD/04/2026, the limit is...",
  "created_at": "2026-04-09T19:01:03Z"
}
```

> Returns only the AI message. The human message is saved to the DB internally by the RAG chain.

**Response `404 Not Found`** — session does not exist:

```json
{ "detail": "Not found." }
```

**Response `400 Bad Request`** — RAG chain error (e.g. rate limit, model unavailable):

```json
{ "detail": "Service error: 429 rate limit exceeded." }
```

---

#### `DELETE /api/sessions/{id}/messages/{message_id}/`

Delete a single message. The rest of the session history is preserved — the RAG chain works with whatever messages remain.

**Response `204 No Content`**

**Response `404 Not Found`** — session or message does not exist:

```json
{ "detail": "Not found." }
```

---

#### `GET /api/sessions/{id}/messages/`

List all messages in a session in chronological order.

**Response `200 OK`:**

```json
[
  {
    "id": 1,
    "session": 1,
    "role": "human",
    "content": "What is the FX limit for payment institutions?",
    "created_at": "2026-04-09T19:01:00Z"
  },
  {
    "id": 2,
    "session": 1,
    "role": "ai",
    "content": "According to NBE Directive FXD/04/2026, the limit is...",
    "created_at": "2026-04-09T19:01:03Z"
  }
]
```

**Response `404 Not Found`** — session does not exist:

```json
{ "detail": "Not found." }
```

---

## Error Format

All errors follow DRF's standard envelope:

```json
{ "detail": "Human-readable error message." }
```

---

## Design Notes

**Why messages are nested under sessions** — messages don't exist independently of a session, so `/api/sessions/{id}/messages/` reflects that ownership clearly. A flat `/api/messages/` endpoint would require filtering by session_id in the query string, which is less obvious.

**Why `POST /messages/` returns only the AI message** — the human message is written to the DB by LangChain's `PostgresChatMessageHistory` internally during the RAG chain invocation. Returning it separately would require reading it back from the DB after the fact, adding a round trip for no real benefit. The client already knows what it sent.

**Why no `PATCH` or `PUT` on messages** — chat messages are immutable. Editing a past message would invalidate the conversation history that the RAG chain uses for context.

**Why individual message deletion is allowed** — deleting a single message leaves a gap in the history, but the RAG chain handles this gracefully; it simply works with whatever messages remain. The only constraint is that `chat_message_history` (managed by LangChain) must also have the corresponding record removed to stay in sync with the Django `ChatMessage` table.

**`message_count` on session** — computed field, not stored. Avoids a separate request to `GET /sessions/{id}/messages/` just to know how long a conversation is.
