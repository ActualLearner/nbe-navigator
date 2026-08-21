"""Parse the official publication date for an NBE document (#94).

Confidence order, highest first:

1. A day-precision date printed on the PDF's first page — the document's
   own date.
2. A month-precision date on that first page.
3. The ``/uploads/YYYY/MM/`` CMS path of the source URL.
4. A listing-date signal from the title (the value NBE's theme glues into
   anchor text). This is when the site listed the document, not necessarily
   its own date, so month precision is the most it may ever contribute.
5. None — an honestly undated document.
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


def _month_precision_date(text: str) -> date | None:
    """Best date in ``text`` truncated to month precision.

    Listing dates are when the site listed a document, not its own date, so
    even a full "December 31, 2025" match may only yield December 2025.
    """
    parsed = _first_day_precision_match(text)
    if parsed:
        return parsed.replace(day=1)
    return _first_month_precision_match(text)


def parse_publication_date(
    markdown_text: str | None,
    title: str | None = None,
    *,
    upload_year: int | None = None,
    upload_month: int | None = None,
    listing_date: str | None = None,
) -> date | None:
    """Return the best publication date for a document, or None.

    Confidence order: first-page content dates beat the ``/uploads/YYYY/MM/``
    path, which beats title listing-date signals (month precision at most).
    """
    first_page = _first_page_of(markdown_text or "")

    parsed = _first_day_precision_match(first_page)
    if parsed:
        return parsed
    parsed = _first_month_precision_match(first_page)
    if parsed:
        return parsed

    path_date = (
        _build_date(upload_year, upload_month, 1)
        if upload_year and upload_month
        else None
    )
    if path_date:
        return path_date

    signal_text = listing_date or title or ""
    return _month_precision_date(signal_text)
