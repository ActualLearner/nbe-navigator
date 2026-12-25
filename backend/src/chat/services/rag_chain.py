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
sources are collected from whichever retrievers actually contributed. The
chunks go in as numbered excerpts the model cites with ``[n]``; code maps the
markers back to documents and pages afterwards (``citations``, #270).
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from math import ceil
from textwrap import shorten
from typing import Any

import sentry_sdk
from asgiref.sync import sync_to_async
from django.utils import timezone

from core.llm import RESTART, LLMUnavailableError, build_llm
from core.prompts import BaseMessage, MessagesPlaceholder, PromptTemplate
from core.vector_store import VectorAdapter, get_vector_store
from documents.services.language_filter import ethiopic_ratio, without_amharic_lines
from documents.services.law_status import later_law_urls

from .citations import (
    Citation,
    Excerpt,
    format_context,
    lookup_documents,
    number_excerpts,
    resolve_citations,
)
from .figures import unsupported_figures
from .question_signals import QueryPlan, build_plan
from .small_talk import small_talk_reply
from .structured_retrieval import (
    StructuredContext,
    build_structured_context,
    document_cards,
)

logger = logging.getLogger(__name__)

# How many chunks semantic retrieval fetches per question. Check a change with
# `manage.py run_retrieval_eval`: 5 chunks missed 5 of 48 passages that 10 find.
RETRIEVAL_K = 10
# Passages added from laws that replaced or amended the ones found. For ten questions
# answered by an amendment (Dec 2026) the search alone found 4; 4 more found 9, 6 all.
LATER_LAWS_K = 6
# The first model takes 8,000 tokens: 2,048 of them for the answer, about 900 for the
# instructions, and some for the conversation. A longer prompt goes to a weaker model.
CONTEXT_TOKENS = 4500

# D21: the answer LLM may place this marker on its own line where a
# document-list UI belongs; it is stripped before display/persistence and the
# parsed ids choose what `_shown_documents` lists.
_DOCUMENT_TAG_RE = re.compile(r"<<documents:\s*([^>]*)>>")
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
            try:
                doc_id = int(part)
            except ValueError:
                continue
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
    ``citations`` lists the excerpts the answer cites with ``[n]`` markers,
    numbered as they appear in ``answer`` (#270).
    """

    answer: str
    source_urls: list[str]
    came_from_structured_facts: bool
    citations: tuple[Citation, ...] = ()


_REPHRASE_SYSTEM = (
    "Given a chat history and the latest user question, formulate a standalone "
    "question. Do NOT answer it, just rewrite it."
)

_BASE_SYSTEM = (
    "You are Birr AI. You answer questions about Ethiopia's financial and tax "
    "rules for business owners, bankers, accountants and lawyers, from the public "
    "documents of the National Bank of Ethiopia, the Ministry of Revenue, the "
    "Ethiopian Capital Market Authority and the Ethiopian Securities Exchange.\n"
    "Two kinds of grounding may appear below:\n"
    "1. STRUCTURED DOCUMENT FACTS — exact counts, dates, and document lists "
    "pulled directly from the document database. Trust these for any question "
    "about how many documents exist, whether a document is available, or which "
    "documents match a category or date. Never invent or recompute counts.\n"
    "2. Context — numbered excerpts retrieved from document text, each headed "
    "by its number in square brackets, its document title and, when known, its "
    "page. Use these to explain content.\n"
    "Answer using ONLY the information below.\n"
    "How to write:\n"
    "- Give the answer in the first sentence, with its figure, limit or date. Add "
    "only the conditions and exceptions that change it.\n"
    "- Use plain words and short sentences. Use a list for steps or requirements "
    "and a Markdown table to compare several values. No headings in a short "
    "answer, no HTML.\n"
    "- Name the directive or proclamation a rule comes from. If the excerpts hold "
    "an older and a newer version, use the newer one and say so.\n"
    '- An excerpt headed "No longer in force" is history: never give its rule as '
    "today's. If the law that replaced it isn't among the excerpts, say that the "
    'rule was replaced and by which law. Where an excerpt is headed "Amended by" '
    "and the amendment is here too, the amendment wins, for the cases it names; "
    "the older rule still holds for the others.\n"
    '- An excerpt headed "Draft" is a proposal and not the law. Never give its rule as '
    "the answer to what applies today: give the rule in force and add what the draft "
    "would change. If the rule in force isn't among the excerpts, say so first, and "
    "call the draft a draft.\n"
    "- The reader can't see the excerpts, so never mention excerpts, context or "
    "structured facts. If the answer isn't there, say in one sentence that you "
    "couldn't find it in the documents you can search, then give the closest thing "
    "you did find, if there is one. If the question is about something else "
    "altogether, don't answer it from memory: say in one sentence that you only "
    "answer from Ethiopia's official financial and tax documents.\n"
    "- Reply in the language of the question, unless you are asked for another one.\n"
    "Cite the Context excerpts you use: put the excerpt's number in square "
    "brackets right after the claim it supports, e.g. [1], or [1][3] for "
    "several. Use only numbers that head an excerpt below; never cite "
    "STRUCTURED DOCUMENT FACTS with brackets. Do not add a list of sources or "
    "references at the end; the caller shows it.\n\n"
    "STRUCTURED DOCUMENT FACTS:\n{structured_facts}\n\n"
    "Context:\n{context}"
)

# After the excerpts, where the model weighs it most.
_REMINDER = (
    "\n\nBefore you write: today is {today}. Compare every date in the excerpts "
    "with it. Where a rule came in by steps or had a transition period that is "
    "over, state only the final step, as the rule in force now; don't list the "
    "earlier ones unless asked. If a rule depends on a group or term the "
    "excerpts don't define, say so; never guess what it means. Put the excerpt's "
    "number after every claim."
)

# Sent with an answer whose rate or amount stands in none of the excerpts.
_FIGURE_REMINDER = (
    "The excerpts don't contain {figures}. Answer the question again, using only "
    "figures that stand in the excerpts. If they don't give the figure that was asked "
    "for, say that you couldn't find it. Don't mention this correction."
)
_LANGUAGE_REMINDER = (
    "Your answer is in Amharic. Unless the question is too, write it again in the "
    "language of the question. Don't mention this correction."
)
_FIGURE_WARNING = (
    "\n\nI couldn't find {figures} in the documents I searched, so check the source "
    "before you rely on it."
)

_TITLE_INSTRUCTION = (
    "\n\nAt the very end of your response, on a new line, add a title for this "
    "conversation inside <n></n> tags: 3 to 6 words that name its subject in the "
    "user's own terms, in sentence case.\n"
    "Example: <n>Daily cash withdrawal limit</n>"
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
    "exist. Never mention document ids anywhere else in your answer."
)

_SCOPED_DOCUMENT_NOTE = (
    "The user has restricted this question to the specific document(s) listed "
    "in STRUCTURED DOCUMENT FACTS. Answer only from those documents' facts and "
    "excerpts; if they do not contain the answer, say so plainly instead of "
    "drawing on other documents.\n\n"
)


def _wants_amharic(question: str, history: list[BaseMessage]) -> bool:
    """Whether a question is written in Amharic or, earlier or now, asks for it."""
    asked = [question, *(m.content for m in history if m.role == "user")]
    return ethiopic_ratio(question) > 0 or any("amharic" in a.lower() for a in asked)


def _fit_context(docs: list) -> list:
    """The passages without their Amharic, up to what the first model can read.

    A letter of Amharic costs it 2.3 tokens. Other characters come at 2.9 to a token,
    averaged over the index with its many tables. The best passages come first, so
    the last ones go.
    """
    fitting = []
    left = float(CONTEXT_TOKENS)
    for doc in docs:
        text = without_amharic_lines(doc.page_content)
        amharic = ethiopic_ratio(text) * len(text)
        cost = amharic * 2.3 + (len(text) - amharic) / 2.9
        if cost <= left:
            left -= cost
            fitting.append(replace(doc, page_content=text))
    return fitting


class RagChatBot:
    """Async chat orchestrator. Always instantiate via ``await RagChatBot.create()``."""

    def __init__(self, vector_store: VectorAdapter, llm: Any, rephraser: Any = None):
        self.vector_store = vector_store
        self.llm = llm
        self.rephraser = rephraser or llm

    @classmethod
    async def create(
        cls,
        model_name: str | None = None,
        temperature: float | None = None,
    ) -> RagChatBot:
        """Async factory — the only correct way to instantiate RagChatBot."""
        from django.conf import settings

        vector_store = await get_vector_store()
        # A tier's model leads the chain; the configured fallbacks follow it.
        chain = settings.LLM_CHAIN
        if model_name:
            chain = f"{model_name},{chain}"
        llm = build_llm(
            chain,
            temperature=(
                settings.ANSWER_TEMPERATURE if temperature is None else temperature
            ),
            max_tokens=settings.ANSWER_MAX_TOKENS,
            # At "low" the model misread figures and explained terms the
            # documents don't define (Dec 2026); "medium" takes a second longer.
            reasoning_effort="medium",
            timeout=settings.LLM_TIMEOUT_SECONDS,
        )
        # The answering model has tokens for one or two answers a minute: rewriting the
        # question with it can leave the answer to a weaker one.
        rephraser = build_llm(
            f"{settings.LLM_ROUTER_CHAIN},{settings.LLM_CHAIN}",
            max_tokens=512,
            timeout=settings.LLM_TIMEOUT_SECONDS,
        )
        return cls(vector_store, llm, rephraser)

    # ── Retrieval helpers ─────────────────────────────────────────────────────

    async def _standalone_question(
        self, question: str, history: list[BaseMessage]
    ) -> str:
        """Rewrite a follow-up into a standalone question using chat history."""
        if not history:
            return question
        prompt = PromptTemplate.from_messages(
            [
                ("system", _REPHRASE_SYSTEM),
                MessagesPlaceholder("chat_history"),
                ("human", "{input}"),
            ]
        )
        messages = prompt.format_messages(input=question, chat_history=history)
        return (await self.rephraser.ainvoke(messages)).content.strip()

    async def _retrieve(
        self,
        query: str,
        *,
        group_by_document: bool = False,
        source_urls: list[str] | None = None,
    ) -> list:
        if source_urls is not None and not source_urls:
            return []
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
                out.append(d)
                continue
            if url in seen:
                continue
            seen.add(url)
            out.append(d)
        return out

    @classmethod
    async def _excerpts(cls, docs: list, *, amharic: bool) -> list[Excerpt]:
        """Number the chunks for the prompt, titled from their Document rows."""
        if not amharic:
            docs = _fit_context(docs)
        documents = await sync_to_async(lookup_documents)(
            [cls._doc_source_url(d) for d in docs]
        )
        return number_excerpts(docs, documents)

    async def _from_later_laws(self, query: str, docs: list) -> list:
        """The best passages of the laws that replaced or amended the ones found.

        An amendment is a few lines long and names articles, not subjects, so the
        search ranks it below the older text it changes.
        """
        urls = {url for doc in docs if (url := self._doc_source_url(doc))}
        later = await sync_to_async(later_law_urls)(urls) if urls else []
        if not later:
            return []
        return await self.vector_store.asearch(query, k=LATER_LAWS_K, source_urls=later)

    @classmethod
    def _balance_comparison(cls, docs: list) -> tuple[list, str | None]:
        """Give each compared document an equal share, or warn that there is only one."""
        documents = {url for doc in docs if (url := cls._doc_source_url(doc))}
        if len(documents) < 2:
            return docs, (
                "Only one document was found for this comparison. Compare what "
                "it says about both sides. If one side needs another document, "
                "say that you couldn't find it."
            )
        share = ceil(len(docs) / len(documents))
        taken: Counter[str] = Counter()
        balanced = []
        for doc in docs:
            url = cls._doc_source_url(doc)
            if url and taken[url] >= share:
                continue
            taken[url or ""] += 1
            balanced.append(doc)
        return balanced, None

    # ── Context assembly ──────────────────────────────────────────────────────

    async def _gather_context(
        self,
        question: str,
        history: list[BaseMessage],
        explicit_document_ids: tuple[int, ...] = (),
        fallback_document_ids: tuple[int, ...] = (),
    ) -> tuple[QueryPlan, StructuredContext | None, list, str | None]:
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
            pinned_urls = list(structured.scope_urls)

        docs: list = []
        standalone = question
        if plan.topic_text or not plan.has_structured_intent:
            standalone = await self._standalone_question(question, history)
            group_by_doc = plan.intent == "list" and not structured
            source_urls = None
            if plan.explicit_document_ids:
                source_urls = pinned_urls
            elif plan.wants_availability:
                source_urls = list(structured.scope_urls) if structured else []
            elif (
                structured
                and structured.matched_documents
                and plan.intent in ("fact", "summary", "comparison")
            ):
                source_urls = list(structured.scope_urls)
            with sentry_sdk.start_span(
                name="retrieval.semantic", op="retrieval.semantic"
            ):
                docs = await self._retrieve(
                    standalone,
                    group_by_document=group_by_doc,
                    source_urls=source_urls,
                )

        if structured and not self._names_documents(plan, structured):
            structured = None

        comparison_warning = None
        if plan.intent == "comparison":
            docs, comparison_warning = self._balance_comparison(docs)
        elif plan.intent in ("fact", "summary") and not plan.explicit_document_ids:
            docs = docs + await self._from_later_laws(standalone, docs)
        return plan, structured, docs, comparison_warning

    @staticmethod
    def _names_documents(plan: QueryPlan, structured: StructuredContext) -> bool:
        """Whether the listed documents belong in the answer.

        In "explain the directive on exchange bureaus" the category only says where
        to search. Listing its newest documents would present them as sources.
        "Directives from last month" are a set worth showing, if all of it fits.
        """
        if plan.explicit_document_ids or plan.wants_documents or structured.is_empty:
            return True
        listed_all = structured.total_count == len(structured.matched_documents)
        return bool(plan.date_windows) and listed_all

    def _qa_prompt(
        self, is_new_session: bool, *, is_document_scoped: bool = False
    ) -> PromptTemplate:
        system = (
            (_SCOPED_DOCUMENT_NOTE if is_document_scoped else "")
            + _BASE_SYSTEM
            + _REMINDER.format(today=f"{timezone.localdate():%-d %B %Y}")
            + (_TITLE_INSTRUCTION if is_new_session else "")
        )
        return PromptTemplate.from_messages(
            [
                ("system", system),
                MessagesPlaceholder("chat_history"),
                ("human", "{input}"),
            ]
        )

    @staticmethod
    def _merge_sources(
        structured: StructuredContext | None, citations: tuple[Citation, ...]
    ) -> list[str]:
        urls = structured.source_urls() if structured else []
        cited = [citation.source_url for citation in citations if citation.source_url]
        return list(dict.fromkeys([*urls, *cited]))

    @staticmethod
    async def _shown_documents(
        structured: StructuredContext | None,
        citations: tuple[Citation, ...] = (),
        picked: tuple[int, ...] = (),
    ) -> list[dict]:
        """The one list of documents under an answer, stored with it.

        What the answer cites comes first, in the order of its numbers, then
        what the model picked from the matches. All matches are listed only if
        it did neither.
        """
        matched = structured.matched_documents if structured else ()
        cards = {doc.id: doc.as_card() for doc in matched}
        cited = [c.document_id for c in citations if c.document_id]
        shown = dict.fromkeys([*cited, *picked] or cards)
        if not cards.keys() >= set(cited):
            cards |= await sync_to_async(document_cards)(cited)
        return [cards[id] for id in shown if id in cards]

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
        excerpts: list[Excerpt],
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
            "context": format_context(
                excerpts,
                include_source_url=(plan is not None and plan.intent == "comparison"),
            )
            or _NO_CONTEXT,
        }

    async def _stream_llm(
        self, formatted_messages: list[dict[str, str]]
    ) -> AsyncIterator[str]:
        """Stream tokens from an LLM client (fallback chain, fake, or test mock)."""
        if hasattr(self.llm, "astream"):
            async for token in self.llm.astream(formatted_messages):
                yield token
        elif hasattr(self.llm, "ainvoke"):
            res = await self.llm.ainvoke(formatted_messages)
            yield res.content if hasattr(res, "content") else str(res)
        elif hasattr(self.llm, "invoke"):
            res = await sync_to_async(self.llm.invoke)(formatted_messages)
            yield res.content if hasattr(res, "content") else str(res)
        elif hasattr(self.llm, "stream"):
            for chunk in self.llm.stream(formatted_messages):
                yield chunk.content if hasattr(chunk, "content") else str(chunk)
        else:
            yield str(self.llm)

    async def _checked_tokens(
        self, messages: list[dict[str, str]], sources: list[str], *, amharic: bool
    ) -> AsyncIterator[str]:
        """Stream an answer, and a second one if the first has a fault code can see.

        That is a figure of its own, or Amharic where nobody asked for it. A figure of
        its own in the second one too gets a warning.
        """
        parts: list[str] = []
        async for token in self._stream_llm(messages):
            if token == RESTART:
                parts.clear()
            else:
                parts.append(token or "")
            yield token
        first = "".join(parts)
        corrections = []
        if invented := unsupported_figures(first, sources):
            logger.warning("Answer with figures from no source: %s", invented)
            corrections.append(_FIGURE_REMINDER.format(figures=" or ".join(invented)))
        if not amharic and ethiopic_ratio(first) > 0.5:
            logger.warning("Answer in Amharic to a question in another language")
            corrections.append(_LANGUAGE_REMINDER)
        if not corrections:
            return

        yield RESTART
        parts.clear()
        try:
            async for token in self._stream_llm(
                [
                    *messages,
                    {"role": "assistant", "content": first},
                    {"role": "user", "content": "\n".join(corrections)},
                ]
            ):
                if token == RESTART:
                    parts.clear()
                else:
                    parts.append(token or "")
                yield token
        except LLMUnavailableError:
            yield RESTART
            parts = [first]
            yield first
        if still := unsupported_figures("".join(parts), sources):
            yield _FIGURE_WARNING.format(figures=" or ".join(still))

    # ── Public API ────────────────────────────────────────────────────────────

    async def stream_answer(
        self,
        question: str,
        history: list[BaseMessage],
        explicit_document_ids: tuple[int, ...] = (),
        fallback_document_ids: tuple[int, ...] = (),
    ) -> AsyncIterator[dict[str, Any]]:
        if not explicit_document_ids and (reply := small_talk_reply(question)):
            yield {
                "done": True,
                "result": AnswerResult(
                    answer=reply, source_urls=[], came_from_structured_facts=False
                ),
                "session_name": None,
                "documents": [],
                "citations": [],
                "small_talk": True,
            }
            return

        # A conversation is named after its first real question.
        is_new_session = all(
            small_talk_reply(message.content)
            for message in history
            if message.role == "user"
        )
        # Entered, not just started: spans attach to the current transaction,
        # so a transaction that is never made current records no stages.
        with sentry_sdk.start_transaction(name="chat.answer", op="chat.answer"):
            plan, structured, docs, comparison_warning = await self._gather_context(
                question, history, explicit_document_ids, fallback_document_ids
            )

            done_event: dict[str, object]
            if plan.explicit_document_ids and structured and structured.is_empty:
                result = AnswerResult(
                    answer=(
                        "That document is no longer available, so I can't "
                        "answer from it."
                    ),
                    source_urls=[],
                    came_from_structured_facts=True,
                )
                yield {
                    "done": True,
                    "result": result,
                    "session_name": None,
                    "documents": [],
                    "citations": [],
                }
                return

            if structured and (
                not plan.topic_text
                or (plan.wants_availability and plan.subject and structured.is_empty)
            ):
                result = AnswerResult(
                    answer=structured.as_answer(),
                    source_urls=structured.source_urls(),
                    came_from_structured_facts=True,
                )
                session_name = (
                    shorten(question, 60, placeholder="…") if is_new_session else None
                )
                done_event = {
                    "done": True,
                    "result": result,
                    "session_name": session_name,
                    "documents": await self._shown_documents(structured),
                    "citations": [],
                }
                yield done_event
                return

            prompt = self._qa_prompt(
                is_new_session,
                is_document_scoped=bool(plan.explicit_document_ids),
            )
            amharic = _wants_amharic(question, history)
            excerpts = await self._excerpts(docs, amharic=amharic)
            inputs = self._chain_inputs(
                question,
                history,
                structured,
                excerpts,
                plan=plan,
                comparison_warning=comparison_warning,
            )
            formatted_messages = prompt.format_messages(**inputs)

            answer_parts: list[str] = []
            with sentry_sdk.start_span(name="llm.generation", op="llm.generation"):
                grounding = [
                    inputs["context"],
                    inputs["structured_facts"],
                    question,
                    *(message.content for message in history),
                ]
                async for token in self._checked_tokens(
                    formatted_messages, grounding, amharic=amharic
                ):
                    if not token:
                        continue
                    if token == RESTART:
                        # The model broke off, and the next one answers from the start.
                        answer_parts.clear()
                        yield {"restart": True}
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
            answer, picked = extract_document_tags(answer, valid_ids)
            # Tokens streamed raw; this corrected text (markers renumbered,
            # unknown ones dropped) replaces them on the client.
            answer, citations = resolve_citations(answer, excerpts)
            result = AnswerResult(
                answer=answer,
                # What was searched but not used is not a source.
                source_urls=self._merge_sources(structured, citations),
                came_from_structured_facts=False,
                citations=citations,
            )
            done_event = {
                "done": True,
                "result": result,
                "session_name": session_name,
                "documents": await self._shown_documents(structured, citations, picked),
                "citations": [c.as_dict() for c in citations],
            }
            yield done_event
