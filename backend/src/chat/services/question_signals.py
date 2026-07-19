"""Deterministic analysis of a chat question.

This module contains **no LLM calls**. It inspects the raw question text with
plain rules and returns a set of *independent, composable* signals. The
orchestrator uses these to decide which deterministic retrievers to run — a
single question can legitimately set several flags at once (e.g. "how many
recent directives are there, and what do they require?" is a count *and* a
recency window *and* a category *and* a content question).

The actual answers (counts, lists, availability) are produced later by ORM
queries in ``structured_retrieval`` — never here, and never by a model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from documents.scraper_config import PDF_HARVEST_SEEDS

# ── Intent patterns ───────────────────────────────────────────────────────────

_COUNT_RE = re.compile(r"\bhow many\b|\bnumber of\b|\bcount of\b|\bhow much\b", re.I)
_AVAILABILITY_RE = re.compile(
    r"\bdo (you|we) have\b|\bis there\b|\bare there\b|\bdo you carry\b|"
    r"\bcan i (find|get)\b|\bhave you got\b",
    re.I,
)
_LIST_RE = re.compile(
    r"\b(which|what) (documents|directives|regulations|proclamations|"
    r"guidelines|notices|forms|reports|bulletins)\b|"
    r"\blist (of |all |the )?\w+|\bshow me\b|\bfind (me )?(documents|directives|"
    r"regulations|proclamations|guidelines|notices|forms|reports)\b",
    re.I,
)

# Markers that the user wants the *content* explained, not just a count/list.
_CONTENT_MARKER_RE = re.compile(
    r"\bwhat (is|are|does|do|was|were)\b|\bexplain\b|\bsummari[sz]e\b|"
    r"\bsummary\b|\bdescribe\b|\btell me about\b|\bdetails?\b|\bmention[s]?\b|"
    r"\bsay[s]? about\b|\brequire(s|ment[s]?)?\b|\bhow (do|does|can|to)\b|"
    r"\bwhy\b|\bcompare\b|\bdifference\b",
    re.I,
)

_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")

# Aliases map common user phrasings to canonical NBE categories that the
# stem-based detector cannot reach (e.g. "quarterly reports" → "Quarterly
# Bulletin"). Each entry is (canonical_category, compiled_pattern).
_CATEGORY_ALIASES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Quarterly Bulletin", re.compile(r"\bquarterly (reports?|bulletins?)\b", re.I)),
    ("Annual Report", re.compile(r"\bannual (reports?|summaries|summary)\b", re.I)),
    ("Financial Stability Report", re.compile(r"\bfinancial stability\b", re.I)),
)


@dataclass(frozen=True, slots=True)
class DateWindow:
    """An inclusive ``(year, month)`` publication-date range.

    NBE documents carry only year+month (parsed from the upload path), so all
    windows are month-granular.
    """

    label: str
    start_year: int
    start_month: int
    end_year: int
    end_month: int


@dataclass(frozen=True, slots=True)
class QuestionSignals:
    wants_count: bool = False
    wants_availability: bool = False
    wants_list: bool = False
    is_content_question: bool = True
    date_window: DateWindow | None = None
    categories: tuple[str, ...] = field(default_factory=tuple)

    @property
    def has_structured_intent(self) -> bool:
        """True when any deterministic ORM retriever should run."""
        return (
            self.wants_count
            or self.wants_availability
            or self.wants_list
            or self.date_window is not None
            or bool(self.categories)
        )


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
            y, m = today.year - 1, 12
        else:
            y, m = today.year, today.month - 1
        return DateWindow("last month", y, m, y, m)

    if "this month" in lowered:
        return DateWindow(
            "this month", today.year, today.month, today.year, today.month
        )

    if "last quarter" in lowered or "previous quarter" in lowered:
        quarter = (today.month - 1) // 3 + 1
        if quarter == 1:
            y, q = today.year - 1, 4
        else:
            y, q = today.year, quarter - 1
        sy, sm, ey, em = _quarter_bounds(y, q)
        return DateWindow("last quarter", sy, sm, ey, em)

    if "this quarter" in lowered:
        quarter = (today.month - 1) // 3 + 1
        sy, sm, ey, em = _quarter_bounds(today.year, quarter)
        # Cap the end at the current month — the quarter isn't over yet.
        return DateWindow("this quarter", sy, sm, today.year, min(em, today.month))

    if "last year" in lowered or "previous year" in lowered:
        y = today.year - 1
        return DateWindow("last year", y, 1, y, 12)

    if "this year" in lowered:
        return DateWindow("this year", today.year, 1, today.year, today.month)

    # Explicit four-digit year, e.g. "in 2024" / "released in 2023".
    match = _YEAR_RE.search(lowered)
    if match:
        y = int(match.group())
        return DateWindow(str(y), y, 1, y, 12)

    return None


def _detect_categories(text: str) -> tuple[str, ...]:
    """Match canonical NBE categories named in the question.

    Uses the live seed categories so detection stays in sync with what the
    harvester actually ingests. Matching is word-boundary and singular/plural
    tolerant (e.g. "directive" and "directives" both hit the "Directives"
    category). Common synonyms that the stem detector cannot reach are handled
    by the ``_CATEGORY_ALIASES`` table checked first.
    """
    lowered = text.lower()
    found: list[str] = []
    # Alias matches first — these cover phrasings the stem detector misses.
    for category, pattern in _CATEGORY_ALIASES:
        if pattern.search(lowered) and category not in found:
            found.append(category)
    for seed in PDF_HARVEST_SEEDS:
        category = seed.category
        stem = category.lower().rstrip("s")
        # Match the stem followed by an optional trailing "s" at a word boundary.
        pattern = re.compile(rf"\b{re.escape(stem)}s?\b")
        if pattern.search(lowered) and category not in found:
            found.append(category)
    return tuple(found)


def analyze_question(text: str, *, today: date | None = None) -> QuestionSignals:
    """Extract composable signals from a question. Pure function, no I/O."""
    today = today or date.today()
    text = text or ""

    wants_count = bool(_COUNT_RE.search(text))
    wants_availability = bool(_AVAILABILITY_RE.search(text))
    wants_list = bool(_LIST_RE.search(text))
    date_window = _detect_date_window(text, today)
    categories = _detect_categories(text)

    # A purely structural ask (count/availability/list) with no content marker
    # does not need semantic retrieval — answer it from the database alone.
    structural_only = (
        wants_count or wants_availability or wants_list
    ) and not _CONTENT_MARKER_RE.search(text)

    return QuestionSignals(
        wants_count=wants_count,
        wants_availability=wants_availability,
        wants_list=wants_list,
        is_content_question=not structural_only,
        date_window=date_window,
        categories=categories,
    )


@dataclass(frozen=True, slots=True)
class QueryPlan:
    intent: Literal["count", "availability", "list", "fact", "summary", "comparison"]
    temporal_selection: Literal["latest", "earliest", "top_n"] | None
    categories: tuple[str, ...]
    date_window: DateWindow | None
    topic_text: str | None
    explicit_document_ids: tuple[int, ...]
    conversation_scope: bool


def analyze_question_plan(text: str, *, today: date | None = None) -> QueryPlan:
    signals = analyze_question(text, today=today)

    if signals.wants_count:
        intent = "count"
    elif signals.wants_availability:
        intent = "availability"
    elif signals.wants_list:
        intent = "list"
    else:
        intent = "fact"  # default, will be expanded later

    temporal_selection = None  # to be expanded in commit 7

    return QueryPlan(
        intent=intent,  # type: ignore
        temporal_selection=temporal_selection,
        categories=signals.categories,
        date_window=signals.date_window,
        topic_text=text if signals.is_content_question else None,
        explicit_document_ids=(),
        conversation_scope=False,
    )
