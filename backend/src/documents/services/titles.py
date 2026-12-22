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


def _words(file_name: str) -> str:
    """The words of a file name: "Birritu_138.pdf" is "Birritu 138"."""
    name = _FILE_EXTENSION.sub("", unquote(file_name))
    words = " ".join(re.sub(r"[-_\s]+", " ", name).split())
    if " " not in words:
        words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", words)
    return words


def readable_title(link_text: str, file_name: str) -> str:
    """Replace a title that only says "click me", or is a file name, with its words."""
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
