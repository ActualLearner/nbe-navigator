# Architecture Decision Records (ADRs)

---

## ADR 1: Choosing `pgvector` over Dedicated Vector DBs (Chroma/Pinecone)

**Context:** We need a place to store vector embeddings for the RAG system.

**Decision:** PostgreSQL with the `pgvector` extension.

**Rationale:**

- The backend is already on Django + PostgreSQL. A separate Pinecone adds network latency and deployment complexity.
- ChromaDB is great for local scripts but is not designed for stateless concurrent web requests in a production Django environment.
- `pgvector` keeps all application and AI state in a single ACID-compliant database — one connection string, one backup, one thing to operate.

---

## ADR 2: Bypassing Django ORM for Chat Memory

**Context:** The RAG system needs to remember chat history, but Django REST APIs are stateless.

**Decision:** LangChain's `PostgresChatMessageHistory` via `RunnableWithMessageHistory`, letting LangChain manage its own SQL table directly.

**Rationale:**

- Manually serializing/deserializing Django `ChatMessage` models into LangChain message objects on every request is unnecessary overhead.
- Giving LangChain direct connection access keeps the Django view extremely thin and pushes memory management entirely into the AI service layer.

---

## ADR 3: Google Gemini Embeddings over Local `sentence-transformers`

**Context:** We need a 100% free embedding model.

**Decision:** Google Gemini API (`models/gemini-embedding-001`) over HuggingFace local models.

**Rationale:**

- Local models like `sentence-transformers` require PyTorch — a ~1GB dependency that causes free-tier hosts (Render/Railway) to run out of memory.
- A lightweight API call keeps the Docker image small and deployable anywhere.
- _(Note: upgraded from `001` to `004` due to Google deprecation.)_

---

## ADR 4: Custom `pdfplumber` Extractor over Standard LangChain PDF Loaders

**Context:** NBE directives are complex government PDFs with tables and multi-column layouts.

**Decision:** Custom ETL script using `pdfplumber` that extracts to Markdown before handing off to LangChain.

**Rationale:**

- Standard loaders like `PyPDF2` flatten tables into unreadable strings. When asked about tabular financial data (capital requirements, FX limits, interest rate tables), the LLM hallucinates.
- Pre-processing tables into Markdown lets the LLM reason correctly about row/column relationships.

---

## ADR 5: History-Aware Retriever for Pronoun Resolution (Query Starvation)

**Context:** Users naturally use pronouns in follow-up questions ("When will half of **it** be released?"). Vector search cannot match queries with no meaningful nouns.

**Decision:** Two-step LangChain chain using `create_history_aware_retriever`.

**Rationale:**

- A fast, cheap LLM call intercepts the question, reads chat history, and rewrites it into a standalone query ("When will half of the security deposit be released?") _before_ hitting pgvector.
- This guarantees accurate vector retrieval without the user needing to repeat context in every message.

---

## ADR 6: The Service Object Pattern for AI Logic

**Context:** Initializing vector stores and LLM API connections at Django module load time causes connection pool exhaustion and memory bloat.

**Decision:** All RAG logic is encapsulated in a `RagChatBot` class inside `services/`, instantiated per-request via an async factory (`await RagChatBot.create()`).

**Rationale:**

- **Lazy loading** — connections are only opened when an actual HTTP request arrives.
- **Error isolation** — `ValueError`s raised inside the service (404 model not found, 429 rate limit) map cleanly to HTTP 400 responses in the view layer without leaking implementation details.
