"""Deterministic analysis of a chat question."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, replace
from datetime import date
from typing import Literal

from documents.services.vocabulary import active_category_vocab

logger = logging.getLogger("chat.router")

_COUNT_RE = re.compile(
    r"\bhow many\b|\bnumber of\b|\bcount of\b|\bhow much\b|\bhow large\b", re.I
)
_AVAILABILITY_RE = re.compile(
    r"\bdo (you|we) have\b|\bis there\b|\bare there\b|\bdo you carry\b|"
    r"\bcan i (find|get)\b|\bhave you got\b|\bavailable\b|\bis .* available\b",
    re.I,
)
_LIST_RE = re.compile(
    r"\b(which|what) .*?(documents?|directives?|regulations?|proclamations?|"
    r"guidelines?|notices?|forms?|reports?|bulletins?)\b|"
    r"\blist (of |all |the )?\w+|\bshow me\b|\bfind (me )?(documents?|directives?|"
    r"regulations?|proclamations?|guidelines?|notices?|forms?|reports?|files?)\b|"
    r"\bwhat's the.*?(document|notice|directive|report|proclamation)\b|"
    r"\bwhat is the.*?(document|notice|directive|report|proclamation)\b",
    re.I,
)

_SUMMARY_RE = re.compile(
    r"\bsummari[sz]e\b|\bsummary\b|\bplain language\b|\bmain points\b", re.I
)
_COMPARISON_RE = re.compile(
    r"\bcompare\b|\bdiffer\b|\bdifference\b|\bchanged between\b|\bchange an earlier\b",
    re.I,
)
_LATEST_RE = re.compile(r"\blatest\b|\bmost recent\b|\brecently\b|\bnewest\b", re.I)
_EARLIEST_RE = re.compile(r"\bearliest\b|\boldest\b", re.I)

_CONTENT_MARKER_RE = re.compile(
    r"\bexplain\b|\bdescribe\b|\btell me about\b|\bdetails?\b|"
    r"\bsay[s]? about\b|\brequire(s|ment[s]?)?\b|\bhow (do|does|can|to)\b|"
    r"\bwhy\b|\bwhat are\b|\bwhat does\b|\bwho is\b|\bwhat documents must\b|"
    r"\bwhat penalties\b|\bwhat reporting\b|\bmention\b|\bdiscuss\b|\bconcerning\b|"
    r"\brelated to\b|\babout\b|\busing only this\b",
    re.I,
)

_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")

# Markers that a question is scoped to a document already in play ("this
# directive", "answer using only this document", "section 4"). Q46–Q50 in
# docs/reference/likely-user-questions.md §10 use this phrasing.
_SCOPE_RE = re.compile(
    r"\bthis (document|directive|regulation|proclamation|notice|guideline|"
    r"report|bulletin|form|circular)\b|"
    r"\busing only\b|\bonly this\b|\bsection \d+\b",
    re.I,
)

# Conversational referents (#53): pronoun-style follow-ups to a document the
# conversation already pinned ("what does it say about X"). Conservative on
# purpose — over-matching would bind later questions to a stale document.
_CONVERSATIONAL_REFERENT_RE = re.compile(
    r"\bwhat does it (say|cover|require|apply|mention)\b"
    r"|\bdoes it (say|cover|require|apply|mention)\b"
    r"|\btell me more\b"
    r"|\bmore (?:detail|details)\b"
    r"|\belaborate\b"
    r"|\bsummarize it\b",
    re.I,
)

_AVAILABILITY_FILLER_RE = re.compile(
    r"\b(?:do|you|we|have|has|got|is|are|there|can|i|find|get|carry|"
    r"available|any|some|the|a|an|please|in|your|collection|"
    r"document|documents|file|files|publication|publications|"
    r"directive|directives|regulation|regulations|proclamation|proclamations|"
    r"guideline|guidelines|circular|circulars|notice|notices|form|forms|"
    r"report|reports|bulletin|bulletins|latest|newest|recent|earliest|oldest|"
    r"last|past|this|previous|month|quarter|year|released|published|from|"
    r"about|regarding|on|of|for|with)\b",
    re.I,
)


def _term_pattern(term: str) -> re.Pattern[str]:
    """Word-boundary pattern for a category name or alias string.

    Shared pluralization handling (#95): a trailing "s" is optional on
    either side, so "Directives" matches "directive"/"directives" and the
    alias "quarterly report" matches "quarterly reports".
    """
    base = term.strip().lower().rstrip("s")
    return re.compile(rf"\b{re.escape(base)}s?\b", re.IGNORECASE)


def _detect_categories(text: str) -> tuple[str, ...]:
    """Recognize category words using active Sources' declared vocabulary.

    Each Source carries a ``category_vocab`` of ``{name, aliases}`` entries
    (declared by its connector, #95); names are the exact Document.category
    strings retrieval filters on.
    """
    found: list[str] = []
    for entry in active_category_vocab():
        terms = (entry["name"], *entry.get("aliases", []))
        if any(_term_pattern(term).search(text) for term in terms):
            name = entry["name"]
            if name not in found:
                found.append(name)
    return tuple(found)


def _availability_topic(text: str, categories: tuple[str, ...]) -> str | None:
    """Extract a subject while leaving category-only availability unscoped."""
    candidate = _AVAILABILITY_FILLER_RE.sub(" ", text or "")
    candidate = _YEAR_RE.sub(" ", candidate)
    category_names = set(categories or _detect_categories(text or ""))
    for entry in active_category_vocab():
        if entry["name"] not in category_names:
            continue
        for term in (entry["name"], *entry.get("aliases", [])):
            candidate = _term_pattern(term).sub(" ", candidate)
    candidate = re.sub(r"[^\w\s/-]", " ", candidate, flags=re.UNICODE)
    candidate = " ".join(candidate.split()).strip(" -/")
    return candidate.lower() or None


@dataclass(frozen=True, slots=True)
class DateWindow:
    label: str
    start_year: int
    start_month: int
    end_year: int
    end_month: int


def _quarter_bounds(year: int, quarter: int) -> tuple[int, int, int, int]:
    start_month = (quarter - 1) * 3 + 1
    end_month = start_month + 2
    return year, start_month, year, end_month


def _detect_date_window(text: str, today: date) -> DateWindow | None:
    lowered = text.lower()
    if (
        "last month" in lowered
        or "previous month" in lowered
        or "past month" in lowered
    ):
        if today.month == 1:
            return DateWindow("last month", today.year - 1, 12, today.year - 1, 12)
        else:
            return DateWindow(
                "last month", today.year, today.month - 1, today.year, today.month - 1
            )
    if "this month" in lowered:
        return DateWindow(
            "this month", today.year, today.month, today.year, today.month
        )
    if "last quarter" in lowered or "previous quarter" in lowered:
        quarter = (today.month - 1) // 3 + 1
        if quarter == 1:
            sy, sm, ey, em = _quarter_bounds(today.year - 1, 4)
        else:
            sy, sm, ey, em = _quarter_bounds(today.year, quarter - 1)
        return DateWindow("last quarter", sy, sm, ey, em)
    if "this quarter" in lowered:
        quarter = (today.month - 1) // 3 + 1
        sy, sm, ey, em = _quarter_bounds(today.year, quarter)
        return DateWindow("this quarter", sy, sm, today.year, min(em, today.month))
    if "last year" in lowered or "previous year" in lowered:
        return DateWindow("last year", today.year - 1, 1, today.year - 1, 12)
    if "this year" in lowered:
        return DateWindow("this year", today.year, 1, today.year, today.month)
    match = _YEAR_RE.search(lowered)
    if match:
        y = int(match.group())
        return DateWindow(str(y), y, 1, y, 12)
    return None


@dataclass(frozen=True, slots=True)
class QueryPlan:
    """The single plan value every question is classified into.

    Carries the intent, the structured-retrieval signals (counts /
    availability / lists), the date window and categories, and the explicit
    document scope. Produced only by ``build_plan`` — the D21 LLM router will
    implement the same contract as a second adapter (D22 regex fallback).
    """

    intent: Literal["count", "availability", "list", "fact", "summary", "comparison"]
    temporal_selection: Literal["latest", "earliest", "top_n"] | None
    categories: tuple[str, ...]
    date_windows: tuple[DateWindow, ...] = ()
    topic_text: str | None = None
    availability_topic: str | None = None
    explicit_document_ids: tuple[int, ...] = ()
    conversation_scope: bool = False
    wants_count: bool = False
    wants_availability: bool = False
    wants_list: bool = False
    is_content_question: bool = True

    @property
    def date_window(self) -> DateWindow | None:
        """Backward-compatible accessor for the (single) primary window."""
        return self.date_windows[0] if self.date_windows else None

    @property
    def has_structured_intent(self) -> bool:
        return (
            self.wants_count
            or self.wants_availability
            or self.wants_list
            or bool(self.date_windows)
            or bool(self.categories)
        )


def build_plan(
    question: str,
    *,
    today: date | None = None,
    explicit_document_ids: tuple[int, ...] = (),
) -> QueryPlan:
    """Classify a question into one complete plan — the single entry point.

    D21/D22 dispatcher: with ``ROUTER_MODE = "llm"`` the plan comes from the
    LLM router adapter; on any router failure it falls back to the regex
    planner below, logging the reason. ``ROUTER_MODE = "regex"`` never calls
    the LLM.
    """
    from django.conf import settings

    if getattr(settings, "ROUTER_MODE", "regex") == "llm":
        from .llm_router import RouterError, llm_build_plan

        try:
            plan = llm_build_plan(question, explicit_document_ids=explicit_document_ids)
            if plan.wants_availability:
                return replace(
                    plan,
                    availability_topic=_availability_topic(question, plan.categories),
                )
            return plan
        except RouterError as exc:
            logger.warning("router fallback: %s", exc)
        except Exception as exc:  # provider SDKs raise assorted types
            logger.warning("router fallback: unexpected error: %s", exc)
    return build_regex_plan(
        question, today=today, explicit_document_ids=explicit_document_ids
    )


def build_regex_plan(
    question: str,
    *,
    today: date | None = None,
    explicit_document_ids: tuple[int, ...] = (),
) -> QueryPlan:
    """The deterministic regex planner — kept intact as the D22 fallback."""
    today = today or date.today()
    text = question or ""

    count_match = _COUNT_RE.search(text)
    availability_match = _AVAILABILITY_RE.search(text)
    list_match = _LIST_RE.search(text)
    content_match = _CONTENT_MARKER_RE.search(text)
    summary_match = _SUMMARY_RE.search(text)
    comparison_match = _COMPARISON_RE.search(text)

    # A count subsumes availability/list phrasing ("how many do you have").
    wants_count = count_match is not None
    wants_availability = availability_match is not None and not wants_count
    wants_list = list_match is not None and not wants_count

    date_window = _detect_date_window(text, today)
    categories = _detect_categories(text)
    is_content = bool(content_match or summary_match or comparison_match)

    if comparison_match:
        intent = "comparison"
    elif summary_match:
        intent = "summary"
    elif wants_count:
        intent = "count"
    elif wants_availability:
        intent = "availability"
    elif wants_list or (is_content and content_match is None):
        intent = "list"
    else:
        intent = "fact"

    if intent == "fact" and wants_list:
        intent = "list"

    lowered = text.lower()
    if (
        "what reporting" in lowered
        or "what penalties" in lowered
        or "what documents must" in lowered
        or "simpler terms" in lowered
    ):
        intent = "fact"

    temporal_selection = None
    if _LATEST_RE.search(text):
        temporal_selection = "latest"
    elif _EARLIEST_RE.search(text):
        temporal_selection = "earliest"

    return QueryPlan(
        intent=intent,
        temporal_selection=temporal_selection,
        categories=categories,
        date_windows=(date_window,) if date_window else (),
        topic_text=text if is_content else None,
        availability_topic=(
            _availability_topic(text, categories) if wants_availability else None
        ),
        explicit_document_ids=tuple(explicit_document_ids),
        conversation_scope=(
            bool(explicit_document_ids)
            or bool(_SCOPE_RE.search(text))
            or bool(_CONVERSATIONAL_REFERENT_RE.search(text))
        ),
        wants_count=wants_count,
        wants_availability=wants_availability,
        wants_list=wants_list,
        is_content_question=is_content,
    )
