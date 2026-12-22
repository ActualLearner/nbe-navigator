"""Titles people can read, from link texts and file names."""

from __future__ import annotations

import re
from urllib.parse import unquote

# "Read Here", "ReAD the report", "View Fees". Not "open": "Open Market Operations".
_LINK_PHRASE = re.compile(
    r"^(?:read|view|download|click)\b(?:\s+(?:here|the|this|more|now)\b)*\s*(?P<colon>:?)\s*",
    re.IGNORECASE,
)
_FILE_EXTENSION = re.compile(r"\.(?:pdf|docx?|xlsx?|pptx?|csv|zip)$", re.IGNORECASE)

# Anything with a digit is the number of a law ("SBB/87/2024") and stays as it is.
_NUMBER_OR_WORD = re.compile(r"(?P<number>\S*\d\S*)|(?P<word>[^\W\d_]+)")
_SMALL_WORDS = frozenset(
    "a an and as at by for from in into of on or the to under with".split()
)
_ABBREVIATIONS = frozenset(
    "AML ATM CFT DBE ECMA ESX ETB FX GDP ICT IFRS KYC NBE PLC POS SME TIN USD VAT".split()
)


def _words(file_name: str) -> str:
    """The words of a file name: "Birritu_138.pdf" is "Birritu 138"."""
    name = _FILE_EXTENSION.sub("", unquote(file_name))
    words = " ".join(re.sub(r"[-_\s]+", " ", name).split())
    if " " not in words:
        words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", words)
    return words


def _calm_word(match: re.Match[str]) -> str:
    if number := match["number"]:
        return re.sub(r"(?<=\d)(ST|ND|RD|TH)\b", lambda end: end[0].lower(), number)
    word, before = match["word"], match.string[: match.start()]
    if not word.isupper() or word in _ABBREVIATIONS or re.fullmatch("[IVX]{2,}", word):
        return word
    # "OF" inside a phrase, and the end of "ECMA’S".
    inside = word.lower() in _SMALL_WORDS and re.search(r"[^\W\d_] $", before)
    if inside or re.search(r"\w[’']$", before):
        return word.lower()
    return word.capitalize()


def _without_capitals(title: str) -> str:
    """Make "SBB/87/2024 LARGE EXPOSURES" "SBB/87/2024 Large Exposures"."""
    words = [match["word"] or "" for match in _NUMBER_OR_WORD.finditer(title)]
    long_words = [word for word in words if len(word) >= 4]
    capitals = sum(word.isupper() for word in long_words)
    if capitals < 2 or capitals < 0.7 * len(long_words):
        return title
    return _NUMBER_OR_WORD.sub(_calm_word, title if " " in title else _words(title))


def readable_title(link_text: str, file_name: str) -> str:
    """The words of a title that says "click me", is a file name, or is in capitals."""
    return _without_capitals(_named(link_text, file_name))


def _named(link_text: str, file_name: str) -> str:
    link = _LINK_PHRASE.match(link_text)
    if link:
        rest = link_text[link.end() :].strip()
        from_file = _words(file_name)
        # "Read Here: List of candidates" names the document itself.
        if rest and (link["colon"] or " " not in from_file):
            return rest
        return from_file or link_text
    if _FILE_EXTENSION.search(link_text):
        return _words(link_text) or link_text
    return link_text
