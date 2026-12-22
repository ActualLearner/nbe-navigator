"""Split extracted markdown into chunks that know which PDF page they came from.

The extractor heads each page with ``## Page N``. A chunk's pages are the ones
in effect where it starts and ends, so a citation can open the file there.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from typing import NamedTuple

from core.splitter import RecursiveCharacterTextSplitter

PAGE_HEADING_RE = re.compile(r"^## Page (\d+)[ \t]*$", re.MULTILINE)

_splitter = RecursiveCharacterTextSplitter(
    chunk_size=1000,
    chunk_overlap=100,
    separators=["\n\n", "\n", " ", ""],
)
# What a full chunk adds to the ones before it, to guess how many a text needs.
NEW_CHARACTERS_PER_CHUNK = 900


class TextChunk(NamedTuple):
    text: str
    page: int | None  # None when the text has no pages, such as an HTML page
    page_end: int | None

    def page_metadata(self) -> dict[str, int]:
        """The page keys for a stored chunk; ``page_end`` only when it differs."""
        if self.page is None or self.page_end is None:
            return {}
        if self.page == self.page_end:
            return {"page": self.page}
        return {"page": self.page, "page_end": self.page_end}


def split_markdown(markdown: str) -> list[TextChunk]:
    headings = list(PAGE_HEADING_RE.finditer(markdown))
    starts = [heading.start() for heading in headings]
    ends = [heading.end() for heading in headings]
    numbers = [int(heading.group(1)) for heading in headings]

    chunks = []
    earliest = 0
    for text in _splitter.split_text(markdown):
        # A chunk is a slice of the markdown that begins at most one overlap
        # before the previous chunk's end, so repeated text finds its own page.
        start = markdown.index(text, earliest)
        end = start + len(text)
        earliest = max(start, end - _splitter.chunk_overlap)
        if not headings:
            chunks.append(TextChunk(text, None, None))
            continue
        # Text above the first heading is the title line: call it that page.
        first = max(0, bisect_right(starts, start) - 1)
        # A heading that ends the chunk has none of its page's text in it.
        last = max(first, bisect_right(ends, end - 1) - 1)
        chunks.append(TextChunk(text, numbers[first], numbers[last]))
    return chunks
