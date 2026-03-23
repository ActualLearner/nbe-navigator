# System Architecture

## 1. Tech Stack
- **Backend Framework:** Python, Django, Django REST Framework (DRF)
- **Database:** PostgreSQL
- **Vector Storage:** `pgvector` (PostgreSQL extension)
- **AI Orchestration:** LangChain
- **Embeddings Model:** Google Gemini API (`langchain-google-genai`)
- **LLM Engine:** Groq API (`ChatGroq` - Llama 3 / Mixtral)
- **PDF Extraction:** `pdfplumber` (Custom ETL script)

## 2. High-Level Data Flow

### A. The ETL Pipeline (Extract, Transform, Load)
1. `extractor.py` reads raw NBE PDFs.
2. Formats tables to Markdown and handles multi-column layouts.
3. LangChain `RecursiveCharacterTextSplitter` chunks the Markdown.
4. Gemini API converts chunks into vector embeddings.
5. Vectors and original text are saved to the `pgvector` database.

### B. The RAG Query Pipeline
1. User sends a `POST` request to `/api/chat/` with `{"session_id": 1, "message": "What is the FX limit?"}`.
2. Django fetches previous chat history from PostgreSQL using `PostgresChatMessageHistory`.
3. The user's message is embedded via Gemini API.
4. `pgvector` performs a similarity search to find the most relevant NBE directive chunks.
5. LangChain combines the Context + Chat History + User Prompt and sends it to Groq LLM.
6. Groq generates the answer, which is saved to the DB and returned to the user as a JSON response.

## 3. Database Schema (Core Models)
- `Document`: Stores metadata about the NBE directive (Title, Issue Date).
- `VectorChunk`: Stores the text chunk and the `pgvector` embedding.
- `ChatSession`: Tracks the user session.
- `ChatMessage`: Stores individual Human/AI interactions for stateless memory injection.