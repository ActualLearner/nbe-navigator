# Data Model — ER Diagram

NBE Navigator uses a single PostgreSQL database for both application data and vector embeddings.

```mermaid
erDiagram
    Document {
        uuid id PK
        string title
        string source_url
        string content_hash
        date issue_date
        datetime ingested_at
    }

    VectorChunk {
        uuid id PK
        uuid document_id FK
        text content
        vector embedding
        int chunk_index
    }

    ChatSession {
        int id PK
        string session_key
        datetime created_at
    }

    ChatMessage {
        int id PK
        int session_id FK
        string role
        text content
        datetime created_at
    }

    Document ||--o{ VectorChunk : "is split into"
    ChatSession ||--o{ ChatMessage : "contains"
```

## Notes

**`VectorChunk.embedding`** is a `pgvector` column (`vector(768)`). Similarity search runs directly in PostgreSQL via an HNSW index — no separate vector database needed.

**`ChatMessage`** is the Django model representation. LangChain also maintains its own `chat_message_history` table via `PostgresChatMessageHistory`, which it manages directly without going through the Django ORM. Both tables live in the same database. See [ADR 2](../ADRS.md#adr-2-bypassing-django-orm-for-chat-memory).

**`Document.content_hash`** (Phase 2) — a hash of the PDF content used to make ingestion idempotent. Re-running the crawler on an unchanged directive is a no-op.
