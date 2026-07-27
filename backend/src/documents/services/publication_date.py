"""Parse the official publication date printed on an NBE document.

NBE link texts and PDF cover pages usually carry a Gregorian date in one of
a few English formats ("December 31, 2025", "21st day of July, 2026",
"July 2024"). The parser prefers day-precision matches, and searches the
scraped title before the extracted first page — the title dates come from
NBE's own listing and are the most reliable.
"""

from __future__ import annotations

import re
from datetime import date

MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "sept": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}

_MONTH = (
    r"(january|february|march|april|may|june|july"
    r"|august|september|sept|october|november|december)"
)
_ORDINAL = r"(?:st|nd|rd|th)?"

# "December 31, 2025" / "December 31st 2025"
MONTH_DAY_YEAR_RE = re.compile(
    rf"\b{_MONTH}\s+(\d{{1,2}}){_ORDINAL}\s*,?\s+(\d{{4}})\b", re.IGNORECASE
)
# "21 July 2026" / "21st day of July, 2026"
DAY_MONTH_YEAR_RE = re.compile(
    rf"\b(\d{{1,2}}){_ORDINAL}\s+(?:day\s+of\s+)?{_MONTH}\s*,?\s+(\d{{4}})\b",
    re.IGNORECASE,
)
# "July 2024" — month precision only; day defaults to 1.
MONTH_YEAR_RE = re.compile(rf"\b{_MONTH}\s*,?\s+(\d{{4}})\b", re.IGNORECASE)

MIN_YEAR = 1990
MAX_YEARS_AHEAD = 1

# The cover-page date is on page 1; deeper pages cite unrelated dates
# (effective dates of repealed directives, historic proclamations).
FIRST_PAGE_MARKER = "## Page 2"
FIRST_PAGE_FALLBACK_CHARS = 4000


def _build_date(year: int, month: int, day: int) -> date | None:
    if not (MIN_YEAR <= year <= date.today().year + MAX_YEARS_AHEAD):
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _first_day_precision_match(text: str) -> date | None:
    candidates: list[tuple[int, date]] = []
    for match in MONTH_DAY_YEAR_RE.finditer(text):
        parsed = _build_date(
            int(match.group(3)), MONTHS[match.group(1).lower()], int(match.group(2))
        )
        if parsed:
            candidates.append((match.start(), parsed))
    for match in DAY_MONTH_YEAR_RE.finditer(text):
        parsed = _build_date(
            int(match.group(3)), MONTHS[match.group(2).lower()], int(match.group(1))
        )
        if parsed:
            candidates.append((match.start(), parsed))
    if not candidates:
        return None
    return min(candidates)[1]


def _first_month_precision_match(text: str) -> date | None:
    for match in MONTH_YEAR_RE.finditer(text):
        parsed = _build_date(int(match.group(2)), MONTHS[match.group(1).lower()], 1)
        if parsed:
            return parsed
    return None


def _first_page_of(markdown_text: str) -> str:
    marker = markdown_text.find(FIRST_PAGE_MARKER)
    if marker != -1:
        return markdown_text[:marker]
    return markdown_text[:FIRST_PAGE_FALLBACK_CHARS]


def parse_publication_date(
    markdown_text: str | None, title: str | None = None
) -> date | None:
    """Return the best publication date found in title/first page, or None."""
    title_text = title or ""
    first_page = _first_page_of(markdown_text or "")

    for text in (title_text, first_page):
        parsed = _first_day_precision_match(text)
        if parsed:
            return parsed
    for text in (title_text, first_page):
        parsed = _first_month_precision_match(text)
        if parsed:
            return parsed
    return None
