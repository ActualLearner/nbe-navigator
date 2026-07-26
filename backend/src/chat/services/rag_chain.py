"""Composable chat orchestrator (Birr AI).

This is a *constrained orchestrator* (architecture §9, decision #9), not a
free-form agent. For each question it runs a fixed pipeline:

1. Deterministic signal extraction (``question_signals``) — no LLM.
2. Run the deterministic retrievers the signals imply. These *compose*: a
   single question can need structured metadata facts (counts / availability /
   document lists, answered by plain ORM) **and** semantic chunk retrieval at
   the same time.
3. A single generation step synthesises the answer over the stacked context.
   The LLM only writes prose and rephrases follow-ups — it never counts or
   decides which documents exist.

The structured facts and the retrieved chunks are both placed in the prompt;
sources are collected from whichever retrievers actually contributed.
"""

import re
from collections.abc import AsyncIterator

from asgiref.sync import sync_to_async
from core.vector_store import VectorAdapter, get_vector_store
from langchain_core.messages import BaseMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_groq import ChatGroq

from .question_signals import QueryPlan, analyze_question, analyze_question_plan
from .structured_retrieval import StructuredContext, build_structured_context

_REPHRASE_SYSTEM = (
    "Given a chat history and the latest user question, formulate a standalone "
    "question. Do NOT answer it, just rewrite it."
)

_BASE_SYSTEM = (
    "You are 'Birr AI', a legal copilot for Ethiopian FinTechs navigating "
    "National Bank of Ethiopia (NBE) documents.\n"
    "Two kinds of grounding may appear below:\n"
    "1. STRUCTURED DOCUMENT FACTS — exact counts, dates, and document lists "
    "pulled directly from the document database. Trust these for any question "
    "about how many documents exist, whether a document is available, or which "
    "documents match a category or date. Never invent or recompute counts.\n"
    "2. Context — excerpts retrieved from document text. Use these to explain "
    "content.\n"
    "Answer using ONLY the information below. If neither source answers the "
    "question, say so plainly. When you reference specific documents, name them "
    "and let the caller surface their links.\n\n"
    "STRUCTURED DOCUMENT FACTS:\n{structured_facts}\n\n"
    "Context:\n{context}"
)

_TITLE_INSTRUCTION = (
    "\n\nAt the very end of your response, on a new line, add a 4-7 word title "
    "for this conversation inside <n></n> tags.\n\n"
    "The title must include specific keywords or phrases from the user's message. "
    "Preserve important wording instead of generalizing.\n\n"
    "Avoid generic summaries. Do not rewrite into broad topics—keep it tied to the "
    "exact phrasing and details of this request.\n\n"
    "Reflect the user's intent (e.g. debugging, setup, comparison).\n\n"
    "Include at least one concrete technical term, number, or constraint "
    "from the user's message.\n\n"
    "Example: <n>Foreign Exchange Directive March 2024</n>"
)

_NO_STRUCTURED_FACTS = "(none — this question does not target document metadata)"
_NO_CONTEXT = "(no document excerpts were retrieved for this question)"

_SCOPED_DOCUMENT_NOTE = (
    "The user has restricted this question to the specific document(s) listed "
    "in STRUCTURED DOCUMENT FACTS. Answer only from those documents' facts and "
    "excerpts; if they do not contain the answer, say so plainly instead of "
    "drawing on other documents.\n\n"
)


class RagChatBot:
    """Async chat orchestrator. Always instantiate via ``await RagChatBot.create()``."""

    def __init__(self, vector_store: VectorAdapter, llm: ChatGroq):
        self.vector_store = vector_store
        self.retriever = vector_store.as_retriever(search_kwargs={"k": 5})
        self.llm = llm

    @classmethod
    async def create(
        cls,
        model_name: str = "llama-3.3-70b-versatile",
        temperature: float = 0.2,
    ) -> "RagChatBot":
        """Async factory — the only correct way to instantiate RagChatBot."""
        vector_store = await get_vector_store()
        llm = ChatGroq(model=model_name, temperature=temperature)
        return cls(vector_store, llm)

    # ── Retrieval helpers ─────────────────────────────────────────────────────

    async def _standalone_question(
        self, question: str, history: list[BaseMessage]
    ) -> str:
        """Rewrite a follow-up into a standalone question using chat history."""
        if not history:
            return question
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", _REPHRASE_SYSTEM),
                MessagesPlaceholder("chat_history"),
                ("human", "{input}"),
            ]
        )
        chain = prompt | self.llm | StrOutputParser()
        return await chain.ainvoke({"input": question, "chat_history": history})

    async def _retrieve(
        self,
        query: str,
        *,
        group_by_document: bool = False,
        filter_urls: list[str] | None = None,
    ) -> list:
        """Fetch relevant chunks, tolerating sync/async retriever interfaces.

        The underlying LangChain retriever only accepts a query string, so
        ``group_by_document`` and ``filter_urls`` are applied as post-retrieval
        shaping in Python:

        group_by_document: keep at most one chunk per source document, so a
            "list documents about X" answer spans documents instead of
            repeating several chunks of the same one.
        filter_urls: restrict results to chunks whose ``source_url`` is in this
            set — used when structured retrieval already pinned the relevant
            documents (fact / summary / comparison questions).
        """
        retriever = self.retriever
        if hasattr(retriever, "ainvoke"):
            docs = await retriever.ainvoke(query)
        elif hasattr(retriever, "aget_relevant_documents"):
            docs = await retriever.aget_relevant_documents(query)
        else:
            docs = await sync_to_async(retriever.get_relevant_documents)(query)

        docs = self._apply_filter_urls(docs, filter_urls)
        if group_by_document:
            docs = self._dedupe_by_document(docs)
        return docs

    @staticmethod
    def _doc_source_url(doc: object) -> str | None:
        metadata = getattr(doc, "metadata", None)
        if metadata is None and isinstance(doc, dict):
            metadata = doc.get("metadata")
        if isinstance(metadata, dict):
            return metadata.get("source_url")
        return None

    @classmethod
    def _apply_filter_urls(cls, docs: list, filter_urls: list[str] | None) -> list:
        if not filter_urls:
            return docs
        allowed = set(filter_urls)
        filtered = [d for d in docs if cls._doc_source_url(d) in allowed]
        # If filtering removes everything (e.g. the pinned documents have no
        # embedded chunks yet), fall back to the unfiltered set rather than
        # answering with no context at all.
        return filtered or docs

    @classmethod
    def _dedupe_by_document(cls, docs: list) -> list:
        seen: set[str] = set()
        out: list = []
        for d in docs:
            url = cls._doc_source_url(d)
            if url is None:
                out.append(d)  # keep chunks we can't attribute to a document
                continue
            if url in seen:
                continue
            seen.add(url)
            out.append(d)
        return out

    @staticmethod
    def _doc_text(doc: object) -> str:
        if hasattr(doc, "page_content"):
            return doc.page_content or ""
        if isinstance(doc, dict):
            return doc.get("text") or doc.get("page_content") or ""
        return str(doc)

    @classmethod
    def _format_docs(cls, docs: list, prefix_source: bool = False) -> str:
        parts = []
        for d in docs:
            text = cls._doc_text(d)
            if not text.strip():
                continue
            if prefix_source:
                m = (
                    getattr(d, "metadata", {})
                    if not isinstance(d, dict)
                    else d.get("metadata", {})
                )
                url = m.get("source_url")
                if url:
                    text = f"Source: {url}\n{text}"
            parts.append(text)
        return "\n\n".join(parts) if parts else _NO_CONTEXT

    @staticmethod
    def _collect_source_urls(context: object) -> list[str]:
        """Extract unique source URLs from retrieved documents in order."""
        if not context:
            return []

        urls: list[str] = []
        seen: set[str] = set()

        for item in context if isinstance(context, list) else []:
            metadata = getattr(item, "metadata", None)
            if metadata is None and isinstance(item, dict):
                metadata = item.get("metadata")
            if not isinstance(metadata, dict):
                continue

            source_url = metadata.get("source_url")
            if not source_url or source_url in seen:
                continue

            seen.add(source_url)
            urls.append(source_url)

        return urls

    # ── Context assembly ──────────────────────────────────────────────────────

    async def _gather_context(
        self,
        question: str,
        history: list[BaseMessage],
        explicit_document_ids: tuple[int, ...] = (),
    ) -> tuple[QueryPlan, StructuredContext | None, list, str | None]:
        """Run the deterministic retrievers the question's signals imply.

        These compose: structured metadata and semantic chunks can both be
        gathered for one question. Semantic retrieval is skipped only when the
        question is purely structural (e.g. a bare count), to avoid pulling
        irrelevant excerpts and wasting an embedding call.

        ``explicit_document_ids`` carries the documents the user selected
        (issue #41/#46). When present, structured retrieval resolves exactly
        those documents and semantic retrieval is restricted to their
        ``source_url``s, so "summarize this document" answers from the pinned
        document instead of whatever the embedding search happens to surface.

        The plan is built here exactly once — with the explicit ids folded in —
        and returned so callers never recompute it with divergent inputs.
        """
        signals = analyze_question(question)
        plan = analyze_question_plan(
            question, explicit_document_ids=explicit_document_ids
        )

        structured: StructuredContext | None = None
        if signals.has_structured_intent or plan.explicit_document_ids:
            structured = await sync_to_async(build_structured_context)(plan)

        pinned_urls: list[str] = []
        if plan.explicit_document_ids and structured:
            pinned_urls = structured.source_urls()

        docs: list = []
        if plan.topic_text or not signals.has_structured_intent:
            standalone = await self._standalone_question(question, history)
            group_by_doc = plan.intent == "list" and not structured
            filter_urls = None
            if pinned_urls:
                filter_urls = pinned_urls
            elif (
                structured
                and structured.matched_documents
                and plan.intent in ("fact", "summary", "comparison")
            ):
                filter_urls = structured.source_urls()
            docs = await self._retrieve(
                standalone, group_by_document=group_by_doc, filter_urls=filter_urls
            )

        comparison_warning = None
        if plan.intent == "comparison":
            from math import ceil

            doc_urls = []
            for d in docs:
                m = (
                    getattr(d, "metadata", {})
                    if not isinstance(d, dict)
                    else d.get("metadata", {})
                )
                u = m.get("source_url")
                if u:
                    doc_urls.append(u)
            unique_urls = list(set(doc_urls))
            if len(unique_urls) < 2:
                comparison_warning = (
                    "Insufficient evidence for comparison — "
                    "fewer than 2 distinct documents resolved."
                )
            elif unique_urls:
                max_per_source = ceil(len(docs) / len(unique_urls))
                from collections import Counter

                url_counts = Counter()
                balanced_docs = []
                for d in docs:
                    m = (
                        getattr(d, "metadata", {})
                        if not isinstance(d, dict)
                        else d.get("metadata", {})
                    )
                    url = m.get("source_url")
                    if url:
                        if url_counts[url] < max_per_source:
                            balanced_docs.append(d)
                            url_counts[url] += 1
                    else:
                        balanced_docs.append(d)
                docs = balanced_docs
        return plan, structured, docs, comparison_warning

    def _qa_prompt(
        self, is_new_session: bool, *, is_document_scoped: bool = False
    ) -> ChatPromptTemplate:
        system = (
            (_SCOPED_DOCUMENT_NOTE if is_document_scoped else "")
            + _BASE_SYSTEM
            + (_TITLE_INSTRUCTION if is_new_session else "")
        )
        return ChatPromptTemplate.from_messages(
            [
                ("system", system),
                MessagesPlaceholder("chat_history"),
                ("human", "{input}"),
            ]
        )

    def _merge_sources(
        self, structured: StructuredContext | None, docs: list
    ) -> list[str]:
        urls: list[str] = []
        seen: set[str] = set()
        # Structured matches first — they are the precise answer to navigation
        # questions; chunk sources follow for content grounding.
        for url in (structured.source_urls() if structured else []) + (
            self._collect_source_urls(docs)
        ):
            if url and url not in seen:
                seen.add(url)
                urls.append(url)
        return urls

    @staticmethod
    def _documents_payload(structured: StructuredContext | None) -> list[dict]:
        if not structured:
            return []
        return [
            {
                "id": doc.id,
                "title": doc.title,
                "category": doc.category,
                "publication_date": doc.publication_label,
                "source_url": doc.source_url,
            }
            for doc in structured.matched_documents
        ]

    @staticmethod
    def _split_title(answer: str, is_new_session: bool) -> tuple[str, str | None]:
        if not is_new_session:
            return answer, None
        match = re.search(r"<n>(.*?)</n>", answer, re.IGNORECASE)
        if not match:
            return answer, None
        title = match.group(1).strip()
        cleaned = re.sub(r"\s*<n>.*?</n>", "", answer, flags=re.IGNORECASE).strip()
        return cleaned, title

    def _chain_inputs(
        self,
        question: str,
        history: list[BaseMessage],
        structured: StructuredContext | None,
        docs: list,
        plan=None,
        comparison_warning: str | None = None,
    ) -> dict:
        facts = structured.as_prompt_block() if structured else _NO_STRUCTURED_FACTS
        if comparison_warning:
            facts += f"\n\n{comparison_warning}"

        return {
            "input": question,
            "chat_history": history,
            "structured_facts": facts,
            "context": self._format_docs(
                docs, prefix_source=(plan is not None and plan.intent == "comparison")
            ),
        }

    # ── Public API ────────────────────────────────────────────────────────────

    async def ask(
        self,
        question: str,
        history: list[BaseMessage],
        explicit_document_ids: tuple[int, ...] = (),
    ) -> tuple[str, str | None, list[str]]:
        is_new_session = len(history) == 0
        plan, structured, docs, comparison_warning = await self._gather_context(
            question, history, explicit_document_ids
        )

        if not plan.topic_text and structured:
            answer = (
                structured.as_prompt_block()
                .replace(
                    "STRUCTURED DOCUMENT FACTS (from the document database — "
                    "these counts and dates are exact):\n",
                    "",
                )
                .strip()
            )
            session_name = (
                ("Document Search" if plan.intent == "list" else "Document Count")
                if is_new_session
                else None
            )
            return answer, session_name, self._merge_sources(structured, docs)

        chain = (
            self._qa_prompt(
                is_new_session,
                is_document_scoped=bool(plan.explicit_document_ids),
            )
            | self.llm
            | StrOutputParser()
        )
        answer = await chain.ainvoke(
            self._chain_inputs(
                question,
                history,
                structured,
                docs,
                plan=plan,
                comparison_warning=comparison_warning,
            )
        )
        answer, session_name = self._split_title(answer, is_new_session)
        return answer, session_name, self._merge_sources(structured, docs)

    async def stream_answer(
        self,
        question: str,
        history: list[BaseMessage],
        explicit_document_ids: tuple[int, ...] = (),
    ) -> AsyncIterator[dict[str, object]]:
        is_new_session = len(history) == 0
        plan, structured, docs, comparison_warning = await self._gather_context(
            question, history, explicit_document_ids
        )

        # Structural-only questions don't need the LLM
        if not plan.topic_text and structured:
            answer = (
                structured.as_prompt_block()
                .replace(
                    "STRUCTURED DOCUMENT FACTS (from the document database — "
                    "these counts and dates are exact):\n",
                    "",
                )
                .strip()
            )
            if is_new_session:
                session_name = (
                    "Document Search" if plan.intent == "list" else "Document Count"
                )
            else:
                session_name = None

            yield {
                "done": True,
                "answer": answer,
                "session_name": session_name,
                "source_urls": self._merge_sources(structured, docs),
                "documents": self._documents_payload(structured),
            }
            return

        chain = (
            self._qa_prompt(
                is_new_session,
                is_document_scoped=bool(plan.explicit_document_ids),
            )
            | self.llm
            | StrOutputParser()
        )
        inputs = self._chain_inputs(
            question,
            history,
            structured,
            docs,
            plan=plan,
            comparison_warning=comparison_warning,
        )

        answer_parts: list[str] = []
        async for token in chain.astream(inputs):
            if not token:
                continue
            answer_parts.append(token)
            yield {"token": token}

        answer = "".join(answer_parts)
        answer, session_name = self._split_title(answer, is_new_session)

        yield {
            "done": True,
            "answer": answer,
            "session_name": session_name,
            "source_urls": self._merge_sources(structured, docs),
            "documents": self._documents_payload(structured),
        }
