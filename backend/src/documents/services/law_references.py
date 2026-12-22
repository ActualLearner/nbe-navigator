"""Which law a document is, and which laws its own text repeals or amends.

Read by rule, never by a model: telling someone that a law no longer applies
has to rest on the words of the law that replaced it. A clause this module
does not understand gives no relation, and the page then says nothing.

References are written one way: "SBB/97/2025", "PROCLAMATION/1360".
"SBB/*/2024" means every SBB directive issued before that one.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from documents.models import Document

# Categories that hold rules, as opposed to reports, news and forms.
LAW_CATEGORY = re.compile(r"directive|regulat|proclamation|guideline", re.IGNORECASE)

# "SBB/97/2025", "MFI-36-2023", "SIB 24 2004", "FXD /70/2021", "MFAD/TRBO/001/2022"
_DIRECTIVE = re.compile(
    r"\b(?P<series>[A-Z]{2,6}(?:\s?/\s?[A-Z]{2,6})?)\s?[-/ ]\s?"
    r"(?P<number>\d{1,3})\s?[-/ ]\s?(?P<year>\d{4}|\d{2})(?!\d)"
)
_PROCLAMATION = re.compile(
    r"\bProclamation\s+(?:\(?as amended\)?\s+)?N[o0]s?[.,:]?\s*"
    r"(?P<number>\d{2,4})\s?/\s?(?P<year>\d{4})",
    re.IGNORECASE,
)
_NOT_A_SERIES = {
    *("NO", "NOS", "ON", "OF", "PAGE", "ART", "DATE", "FAX", "TEL", "BIRR", "PDF"),
    *(month.upper() for month in (*calendar.month_name[1:], *calendar.month_abbr[1:])),
}
# "Proclamation No. 1360/2025" in a title or file name.
_NAMED_PROCLAMATION = re.compile(
    r"PROCLAMATION\D{0,40}?(?P<number>\d{2,4})\s?[-/]\s?\d{4}"
)

_REPEALED = re.compile(
    r"\b(?:is|are|has been|have been|shall be)\s+(?:hereby\s+)?(?:being\s+)?"
    r"(?:repealed|superseded|replaced by (?:this|these) (?:directive|proclamation))"
    # "... shall be repealed at the end of the transition period": not yet.
    r"(?![^.]{0,60}\b(?:at the end|after|upon|when)\b)",
    re.IGNORECASE,
)
_AMENDED = re.compile(
    r"\b(?:is|are)\s+(?:hereby\s+)?(?:further\s+)?amended as follows", re.IGNORECASE
)
# What comes before a reference when only a part of that law is meant.
_PART = re.compile(
    r"\b(?:sub[- ]?)?(?:articles?|atticle|paragraph|annex|section|provisions?)\b",
    re.IGNORECASE,
)
# "Without prejudice to Article 74 of this Proclamation, ..." is about itself.
_ITSELF = re.compile(
    r"\b(?:sub[- ]?)?articles?\b[^,.;]{0,40}\bof (?:this|these) \w+", re.IGNORECASE
)
_ALL_FOREIGN_EXCHANGE = re.compile(
    r"\ball foreign exchange directives\b[^.]{0,120}\brepealed", re.IGNORECASE
)
# A clause starts after a full stop, a numbered item or a heading.
_CLAUSE_START = re.compile(
    r"(?:[.;:”\"]\s+(?=[A-Z0-9“\"(])|\b\d{1,2}[.)]\s?\d?[.)]?\s+(?=[A-Z])"
    r"|\bRepeal(?:ed|s)?(?:\s+(?:Provisions of\s+)?(?:Directives?|Laws?))?\s+(?=[A-Z\d]))"
)
_ABBREVIATED = re.compile(r"\bN[o0]s?\.\s*$", re.IGNORECASE)

# Clauses a person read because their columns were scrambled in the PDF's text.
# 1359/2025, article 54(1), and 1360/2025, article 94(1). Read 2026-12-22.
_READ_BY_HAND = {
    "PROCLAMATION/1359": ("PROCLAMATION/591",),
    "PROCLAMATION/1360": ("PROCLAMATION/592", "PROCLAMATION/1159"),
}


@dataclass(frozen=True, slots=True)
class LawReferences:
    repeals: tuple[str, ...] = ()
    amends: tuple[str, ...] = ()


def _full_year(year: str) -> str:
    if len(year) == 4:
        return year
    return f"19{year}" if int(year) > 90 else f"20{year}"


def _directive(match: re.Match[str]) -> str | None:
    series = re.sub(r"\s", "", match["series"]).upper()
    if series.split("/")[0] in _NOT_A_SERIES:
        return None
    return f"{series}/{int(match['number'])}/{_full_year(match['year'])}"


def _references(text: str) -> list[tuple[int, str]]:
    """Every law named in ``text`` with its position, in order."""
    found = [
        (match.start(), code)
        for match in _DIRECTIVE.finditer(text)
        if (code := _directive(match))
    ]
    found += [
        (match.start(), f"PROCLAMATION/{int(match['number'])}")
        for match in _PROCLAMATION.finditer(text)
    ]
    return sorted(found)


def own_reference(title: str, filename: str, category: str, text: str) -> str:
    """The reference a document is known by, or "" when it has none."""
    is_proclamation = "proclamation" in category.lower()
    # The ministry's titles are Amharic with the number in English: "(No. 979)".
    if is_proclamation and (match := re.search(r"\(No\. (\d{2,4})\)", title)):
        return f"PROCLAMATION/{int(match[1])}"
    for name in (title, filename):
        words = name.replace("_", "-").upper()
        found = [
            (match.start(), code)
            for match in _DIRECTIVE.finditer(words)
            if (code := _directive(match))
        ]
        if match := _NAMED_PROCLAMATION.search(words):
            found.append((match.start(), f"PROCLAMATION/{int(match['number'])}"))
        if found:
            # "MFI/14/2002 Penalty for failure to comply with Proclamation No.
            # 40/1996": a title names its own law first.
            return min(found)[1]
    if is_proclamation:
        # A proclamation repeats its own number in its heading and page headers.
        numbers = [match["number"] for match in _PROCLAMATION.finditer(text[:6000])]
        if numbers and numbers.count(numbers[0]) > 1:
            return f"PROCLAMATION/{int(numbers[0])}"
    return ""


def _clause_before(text: str, end: int) -> str:
    window = text[max(0, end - 700) : end]
    start = 0
    for match in _CLAUSE_START.finditer(window):
        if not _ABBREVIATED.search(window[: match.start() + 1]):
            start = match.end()
    return window[start:]


def read_references(text: str, *, own: str, title: str = "") -> LawReferences:
    """The laws that ``text`` repeals whole, and those it changes in part."""
    text = re.sub(r"[\s*_#|]+", " ", text)
    repeals: dict[str, None] = {}
    amends: dict[str, None] = {}
    for verb in _REPEALED.finditer(text):
        clause = _ITSELF.sub(" ", _clause_before(text, verb.start()))
        previous = 0
        for position, code in _references(clause):
            # "Article 5.5 of Directive No. SBB/78/2021": a part, not the law.
            whole = not _PART.search(clause[previous:position])
            (repeals if whole else amends)[code] = None
            previous = position
    for verb in _AMENDED.finditer(text):
        references = _references(_clause_before(text, verb.start()))
        if references:
            amends[references[-1][1]] = None
    if "amend" in title.lower():
        for _, code in _references(title.upper()):
            amends[code] = None
    for code in _READ_BY_HAND.get(own, ()):
        repeals[code] = None
    if own.startswith("FXD/") and _ALL_FOREIGN_EXCHANGE.search(text):
        repeals[f"FXD/*/{own.rsplit('/', 1)[1]}"] = None
    repeals.pop(own, None)
    for code in (own, *repeals):
        amends.pop(code, None)
    return LawReferences(tuple(repeals), tuple(amends))


def law_fields(document: Document, text: str) -> dict[str, object]:
    """The Document fields that say which law this is and which laws it changes."""
    if not LAW_CATEGORY.search(document.category):
        return {"reference": "", "repeals": [], "amends": []}
    # The institution's title, so that a translation can't change what law this is.
    title = document.original_title or document.title
    own = own_reference(title, document.filename, document.category, text)
    found = read_references(text, own=own, title=title)
    return {
        "reference": own,
        "repeals": list(found.repeals),
        "amends": list(found.amends),
    }
