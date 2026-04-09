# RAG Query Pipeline — Sequence Diagram

The full lifecycle of a single chat request, from HTTP call to JSON response.

```mermaid
sequenceDiagram
    actor User
    participant API as Django View<br/>/api/chat/
    participant RAG as RagChatBot<br/>service
    participant Rewriter as History-Aware<br/>Retriever (Groq)
    participant Gemini as Gemini API<br/>(embeddings)
    participant PG as pgvector<br/>(PostgreSQL)
    participant Groq as Groq API<br/>(Llama 3.3 70B)

    User->>API: POST /api/chat/<br/>{ session_id, message }

    API->>RAG: ask(session_id, message)

    RAG->>PG: Fetch chat history<br/>(PostgresChatMessageHistory)
    PG-->>RAG: Previous messages

    Note over RAG,Rewriter: Query rewrite step — resolves pronouns<br/>e.g. "what about it?" → "what about the FX limit?"
    RAG->>Rewriter: message + chat history
    Rewriter-->>RAG: Standalone query

    RAG->>Gemini: Embed standalone query
    Gemini-->>RAG: Query vector

    RAG->>PG: Similarity search<br/>(top-5 chunks)
    PG-->>RAG: Relevant directive chunks

    RAG->>Groq: System prompt + context chunks<br/>+ chat history + user message
    Groq-->>RAG: Generated answer

    RAG->>PG: Save Human + AI messages
    RAG-->>API: Answer text

    API-->>User: { "answer": "..." }
```

## Key Design Points

**History-aware retriever** — before hitting pgvector, a fast LLM call rewrites the user's message into a self-contained query. This solves _query starvation_: follow-up questions like "When does it expire?" have no nouns for the vector search to latch onto. See [ADR 5](../ADRS.md#adr-5-history-aware-retriever-for-pronoun-resolution-query-starvation).

**Lazy initialisation** — `RagChatBot` is instantiated per-request inside the Django view, not at module load time. This prevents connection pool exhaustion on startup. See [ADR 6](../ADRS.md#adr-6-the-service-object-pattern-for-ai-logic).

**Single database** — both vector similarity search and chat history live in the same PostgreSQL instance. No extra network hops, no separate vector DB to operate. See [ADR 1](../ADRS.md#adr-1-choosing-pgvector-over-dedicated-vector-dbs-chromapinecone).
