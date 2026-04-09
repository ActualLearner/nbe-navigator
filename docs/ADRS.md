# Architecture Decision Records (ADRs)

## ADR 1: Choosing `pgvector` over Dedicated Vector DBs (Chroma/Pinecone)

**Context:** We need a place to store vector embeddings for the RAG system.
**Decision:** We selected PostgreSQL with the `pgvector` extension.
**Rationale:**

- The backend is already utilizing Django and PostgreSQL. Introducing a separate vector database like Pinecone adds unnecessary network latency and deployment complexity.
- ChromaDB is great for local scripts but is not designed for stateless concurrent web requests in a production Django environment. `pgvector` keeps all application and AI state in a single ACID-compliant database.

## ADR 2: Bypassing Django ORM for Chat Memory

**Context:** The RAG system needs to remember chat history, but Django REST APIs are stateless.
**Decision:** We are using LangChain's `PostgresChatMessageHistory` via `RunnableWithMessageHistory`, allowing LangChain to manage the SQL table directly.
**Rationale:**

- Instead of manually serializing/deserializing Django models (`ChatMessage`) into LangChain message objects during every API call, giving LangChain direct connection access to PostgreSQL is highly performant.
- It allows us to keep the Django API layer extremely thin and pushes the memory management complexity entirely into the AI Service layer.

## ADR 3: Google Gemini Embeddings over Local `sentence-transformers`

**Context:** We require a 100% free embedding model for vector generation.
**Decision:** We opted for the Google Gemini API (`models/text-embedding-004`) instead of local HuggingFace models.
**Rationale:**

- Local models like `sentence-transformers` require PyTorch, which adds a ~1GB dependency to the Docker image.
- Using a lightweight API keeps the Django deployment small and allows it to be hosted on free-tier cloud providers (Render/Railway) without crashing server memory limits. _(Note: Upgraded to `004` from `001` due to Google deprecation)._

## ADR 4: Custom `pdfplumber` Script over Standard LangChain PDF Loaders

**Context:** NBE directives are complex government PDFs with tables and multi-column layouts.
**Decision:** I built a custom ETL script using `pdfplumber` to extract to Markdown before passing data to LangChain.
**Rationale:**

- Standard loaders like `PyPDF2` flatten tables into unreadable text strings, which causes the LLM to hallucinate when asked about tabular financial data.
- By pre-processing tables into Markdown, we ensure the LLM can perfectly understand row/column relationships.

## ADR 5: History-Aware Retriever for Pronoun Resolution (Query Starvation)

**Context:** Users naturally use pronouns in follow-up questions (e.g., "When will half of **it** be released?"). Vector databases cannot find answers for queries lacking specific nouns.
**Decision:** Implemented a two-step LLM chain using LangChain's `create_history_aware_retriever`.
**Rationale:**

- The system now uses a fast, cheap LLM call to intercept the user's question, read the chat history, and rewrite the question into a standalone query (e.g., "When will half of the security deposit be released?") _before_ searching `pgvector`. This guarantees high-accuracy vector retrieval.

## ADR 6: The Service Object Pattern for AI Logic

**Context:** Initializing vector stores and LLM API connections at the module level in Django causes database connection pool exhaustion and memory bloat.
**Decision:** Encapsulated all RAG logic inside a `RagChatBot` class within the `services/` directory.
**Rationale:**

- **Lazy Loading:** Database connections and LLMs are only instantiated when an HTTP POST request actually triggers the `ask()` method.
- **Error Handling:** Centralizes error catching (e.g., 404 Model Not Found, 429 Rate Limits) into standard Python `ValueError`s that the Django View can easily translate into HTTP 400 JSON responses.

