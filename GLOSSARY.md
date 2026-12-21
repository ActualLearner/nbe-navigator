# Glossary

The shared language for this repo. Use these terms exactly in code, issues, tests and docs.

## Product

- **Birr AI**: the product name users see. The repo is **nbe-navigator**. Use "Birr AI" in
  user-facing copy.
- **Source**: an institution whose publications we ingest (`nbe`, `mor`, `ecma`, `esx`). A DB row;
  every Document belongs to exactly one Source. Distinguish it from *citation* (below).
- **Corpus**: the public, harvested document collection. There are no private uploads.
- **Topic hub**: a curated, code-defined entry point (e.g. forex & trade, tax) that groups key
  documents and starter questions across sources.

## Ingestion

- **Connector**: per-source Python class that discovers a source's publications. Code, not data.
- **Seed**: a listing page or API endpoint a connector starts discovery from.
- **Sync**: the pipeline run by `sync_docs`: harvest, then embed, then summarize, then deliver alerts.
  - **Quick sync**: hourly; stops paging once it reaches known documents and skips known
    detail pages.
  - **Full sync**: daily; walks every page to reconcile, and carries the embedding budget.
- **Harvest**: discover and register documents, download and extract their text. A **harvest
  run** (`HarvestRun`) records one sync per source.
- **Document**: one corpus item, deduplicated by `source_url`. It is either a downloadable file
  (`doc_kind=file`) or an informational web page (`html_page`, which never appears in the
  library).
- **Extracted markdown**: the durable text of a document. `NULL` means never extracted; `""`
  means extraction was attempted and found no text layer.
- **Fetch backoff**: a failed download is retried with growing delays, so dead links stop
  costing every run.
- **Chunk**: a ~1800-character passage of extracted markdown, prefixed with a contextual header
  (title, source, category, date) and carrying its page number. Chunks are what gets embedded
  and searched.
- **Embed**: write chunk vectors (`halfvec(1536)`, gemini-embedding-001 truncated and
  normalized). Resumable: chunk ids are deterministic, so an interrupted run continues where it
  stopped.
- **Summary card**: the stored plain-language summary of a document: what it is, who it
  affects, key points, dates.
- **Document relation**: a detected link between documents (`amends`, `repeals`) that drives a
  document's **status**: in force, amended or repealed.

## Retrieval and chat

- **Session**: one conversation (`ChatSession`), owned by an account or a guest.
- **Guest**: a visitor without an account, identified by a backend-issued signed **guest token**.
  Guests can chat within the guest limits. Signing up moves their chats to the account.
- **Plan**: the deterministic classification of a question (intent, categories, date window,
  scope) that decides which retrievers run (`question_signals.py`).
- **Structured retrieval**: ORM answers for counts, availability and lists. The rule:
  deterministic code owns the data; the LLM owns the language.
- **Hybrid retrieval**: vector similarity and Postgres full-text search over chunks, merged
  with reciprocal rank fusion. With no embeddings, it degrades to keyword-only search.
- **Standalone question**: a follow-up rewritten with the chat history so it can be answered
  on its own.
- **Scoped question**: a question restricted to explicit documents (`document_ids`, or the
  conversation's referent).
- **Citation**: a numbered reference `[n]` in an answer, resolved to one chunk: document id,
  title and page. Only cited documents are listed under an answer.
- **Eval set**: versioned questions with expected documents, used to measure retrieval
  (recall@k, MRR) before and after retrieval changes.

## Accounts, limits and alerts

- **Guest**: a backend-issued identity created on first chat, with no email. Its chats move into
  the account it later signs in to.
- **Account**: a user proven by an emailed 6-digit code; a password is optional. The backend
  issues the tokens (no third-party auth).
- **Rate limit**: server-side quota on LLM-costing endpoints only: a daily and a burst window
  for guests and accounts, plus a per-IP daily cap for guests.
- **Follow**: a user's alert interest in a source, topic or document. Delivery is **instant**
  or **weekly digest**.
- **Alert event**: one "new document" or "document amended" occurrence, recorded at harvest.
- **Alert delivery**: one send of an event (or digest) to a user. Idempotent per
  (event, user).

## Operations

- **Provider fallback**: answer generation tries Groq first, then Gemini, so one expired key or
  outage degrades instead of failing.
- **Freshness**: the public status of the corpus: last successful sync, document counts per
  source and share searchable by meaning. Served by the API; never hard-coded in the frontend.
- **One-off dyno**: Heroku's ephemeral process; how scheduled syncs run.
