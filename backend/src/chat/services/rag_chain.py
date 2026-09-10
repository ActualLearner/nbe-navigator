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
from dataclasses import dataclass, replace

import sentry_sdk
from asgiref.sync import sync_to_async
from core.vector_store import VectorAdapter, get_vector_store
from langchain_core.messages import BaseMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_groq import ChatGroq

from .question_signals import QueryPlan, build_plan
from .structured_retrieval import StructuredContext, build_structured_context

# How many chunks semantic retrieval fetches per question.
RETRIEVAL_K = 5

# D21: the answer LLM may place this marker on its own line where a
# document-list UI belongs; it is stripped before display/persistence and the
# parsed ids ride the done event (additive SSE field).
_DOCUMENT_TAG_RE = re.compile(r"<<documents:\s*([0-9,\s]*)>>")
MAX_DOCUMENT_TAG_IDS = 20


def extract_document_tags(
    text: str, valid_ids: set[int] | frozenset[int]
) -> tuple[str, tuple[int, ...]]:
    """Strip every ``<<documents:...>>`` marker and parse the referenced ids.

    Unknown ids are dropped, duplicates collapse, and at most 20 ids are kept.
    The returned text never contains the marker — guaranteed even when no id
    is valid, so a hallucinated marker can never reach the user.
    """
    ids: list[int] = []
    seen: set[int] = set()
    for match in _DOCUMENT_TAG_RE.finditer(text):
        for part in match.group(1).split(","):
            part = part.strip()
            if not part:
                continue
            doc_id = int(part)
            if doc_id in valid_ids and doc_id not in seen:
                if len(ids) >= MAX_DOCUMENT_TAG_IDS:
                    break
                seen.add(doc_id)
                ids.append(doc_id)
    clean = _DOCUMENT_TAG_RE.sub("", text)
    return clean, tuple(ids)


@dataclass(frozen=True)
class AnswerResult:
    """Typed outcome of the single answer pipeline.

    ``came_from_structured_facts`` is True when the answer was rendered
    directly from deterministic database facts rather than LLM prose.
    ``document_tag_ids`` carries the ids the LLM tagged inline with
    ``<<documents:...>>`` markers (empty when it emitted none — the caller
    then keeps the default structured-documents UI below the message).
    """

    answer: str
    source_urls: list[str]
    came_from_structured_facts: bool
    document_tag_ids: tuple[int, ...] = ()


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

# D21: when structured results exist, the LLM formats them and marks where
# the document-list UI belongs instead of duplicating the list in prose.
_DOCUMENT_TAG_INSTRUCTION = (
    "The STRUCTURED DOCUMENT FACTS above list matched documents, each with an "
    "id. Write a natural-language answer that references these documents; do "
    "NOT copy the full document list into your prose. Where a document-list "
    "UI should appear in your answer, place on its own line the marker "
    "<<documents:id1,id2,...>> listing ONLY ids taken verbatim from those "
    "facts. Use the marker at most twice and only when matched documents "
    "exist."
)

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
        self.llm = llm

    @classmethod
    async def create(
        cls,
        model_name: str | None = None,
        temperature: float | None = None,
    ) -> "RagChatBot":
        """Async factory — the only correct way to instantiate RagChatBot."""
        from django.conf import settings

        vector_store = await get_vector_store()
        if model_name is None:
            model_name = settings.GROQ_MODEL
        # Cap completion tokens (Groq free-tier TPM counts input + output)
        # and keep the reasoning model from burning budget before answering.
        llm = ChatGroq(
            model=model_name,
            temperature=(
                settings.ANSWER_TEMPERATURE if temperature is None else temperature
            ),
            max_tokens=settings.ANSWER_MAX_TOKENS,
            reasoning_effort="low",
        )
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
        source_urls: list[str] | None = None,
    ) -> list:
        """Fetch relevant chunks through the adapter's scoped search.

        Scoping happens *inside* the search call: when ``source_urls`` is
        given (documents pinned by explicit selection or resolved by
        structured retrieval), only chunks from those documents come back —
        an empty scoped result stays empty.

        group_by_document: keep at most one chunk per source document, so a
            "list documents about X" answer spans documents instead of
            repeating several chunks of the same one.
        """
        docs = await self.vector_store.asearch(
            query, k=RETRIEVAL_K, source_urls=source_urls
        )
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
        fallback_document_ids: tuple[int, ...] = (),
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

        ``fallback_document_ids`` carries the documents the conversation
        already pinned (the prior turn's answer, #53). They are bound only
        when the user pinned none and the plan says the question is
        conversation-scoped, so "what does it say about X" resolves to the
        same document while corpus-wide questions stay corpus-wide.

        The plan is built here exactly once — with the explicit ids folded in —
        and returned so callers never recompute it with divergent inputs.
        """
        # Category recognition now reads Source rows (#95), so the plan
        # build is a DB-touching sync call and must leave the event loop.
        plan = await sync_to_async(build_plan)(
            question, explicit_document_ids=explicit_document_ids
        )
        if (
            not explicit_document_ids
            and fallback_document_ids
            and plan.conversation_scope
        ):
            plan = replace(plan, explicit_document_ids=tuple(fallback_document_ids))

        structured: StructuredContext | None = None
        if plan.has_structured_intent or plan.explicit_document_ids:
            with sentry_sdk.start_span(
                name="retrieval.structured", op="retrieval.structured"
            ):
                structured = await sync_to_async(build_structured_context)(plan)

        pinned_urls: list[str] = []
        if plan.explicit_document_ids and structured:
            pinned_urls = structured.source_urls()

        docs: list = []
        if plan.topic_text or not plan.has_structured_intent:
            standalone = await self._standalone_question(question, history)
            group_by_doc = plan.intent == "list" and not structured
            source_urls = None
            if pinned_urls:
                source_urls = pinned_urls
            elif (
                structured
                and structured.matched_documents
                and plan.intent in ("fact", "summary", "comparison")
            ):
                source_urls = structured.source_urls()
            with sentry_sdk.start_span(
                name="retrieval.semantic", op="retrieval.semantic"
            ):
                docs = await self._retrieve(
                    standalone,
                    group_by_document=group_by_doc,
                    source_urls=source_urls,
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
        if structured and structured.matched_documents:
            facts += f"\n\n{_DOCUMENT_TAG_INSTRUCTION}"

        return {
            "input": question,
            "chat_history": history,
            "structured_facts": facts,
            "context": self._format_docs(
                docs, prefix_source=(plan is not None and plan.intent == "comparison")
            ),
        }

    # ── Public API ────────────────────────────────────────────────────────────

    async def stream_answer(
        self,
        question: str,
        history: list[BaseMessage],
        explicit_document_ids: tuple[int, ...] = (),
        fallback_document_ids: tuple[int, ...] = (),
    ) -> AsyncIterator[dict[str, object]]:
        """The one answer pipeline.

        Yields ``{"token": ...}`` events while the LLM streams prose, then a
        terminal ``{"done": True, "result": AnswerResult, ...}`` event. The
        SSE view consumes the typed ``AnswerResult``.

        ``fallback_document_ids`` is the conversation's previously pinned
        document set (#53); ``_gather_context`` binds it only for
        conversation-scoped questions that carry no explicit ids.
        """
        is_new_session = len(history) == 0
        transaction = sentry_sdk.start_transaction(name="chat.answer", op="chat.answer")
        try:
            plan, structured, docs, comparison_warning = await self._gather_context(
                question, history, explicit_document_ids, fallback_document_ids
            )

            done_event: dict[str, object]
            if not plan.topic_text and structured:
                # Structural-only questions don't need the LLM: the deterministic
                # facts block is the answer, rendered without its prompt header.
                result = AnswerResult(
                    answer=structured.as_answer_block(),
                    source_urls=self._merge_sources(structured, docs),
                    came_from_structured_facts=True,
                )
                session_name = None
                if is_new_session:
                    session_name = (
                        "Document Search" if plan.intent == "list" else "Document Count"
                    )
                done_event = {
                    "done": True,
                    "result": result,
                    "session_name": session_name,
                    "documents": self._documents_payload(structured),
                    "document_tag_ids": [],
                }
                yield done_event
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
            with sentry_sdk.start_span(name="llm.generation", op="llm.generation"):
                async for token in chain.astream(inputs):
                    if not token:
                        continue
                    answer_parts.append(token)
                    yield {"token": token}

            answer, session_name = self._split_title(
                "".join(answer_parts), is_new_session
            )
            valid_ids = (
                frozenset(d.id for d in structured.matched_documents)
                if structured
                else frozenset()
            )
            answer, document_tag_ids = extract_document_tags(answer, valid_ids)
            result = AnswerResult(
                answer=answer,
                source_urls=self._merge_sources(structured, docs),
                came_from_structured_facts=False,
                document_tag_ids=document_tag_ids,
            )
            done_event = {
                "done": True,
                "result": result,
                "session_name": session_name,
                "documents": self._documents_payload(structured) if structured else [],
                "document_tag_ids": list(document_tag_ids),
            }
            yield done_event
        finally:
            # Every exit path (structural return, stream end, consumer abort
            # via aclose) must close the transaction.
            transaction.finish()
