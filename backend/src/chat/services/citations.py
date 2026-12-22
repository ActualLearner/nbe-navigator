"""Numbered citations for chat answers (#270).

The answer model sees the retrieved excerpts numbered ``[1]..[k]``, each
headed by its document title and page, and cites them inline with those
numbers. Code, not the model, owns what a number means: after generation
:func:`resolve_citations` maps every marker back to the excerpt it names,
renumbers the cited excerpts densely in order of first appearance, and drops
any marker that names no excerpt, so a hallucinated ``[9]`` never reaches the
user or the stored message.

Chunks that point at the same place (same ``source_url``, ``page`` and
``page_end``) share one excerpt number, so one number always means one link.

Marker rule. A citation marker is a run of bracketed numbers in prose:
``[2]``, ``[1][3]``, ``[1] [3]``, ``[1, 3]`` or ``[1-3]``. Each number has one
to three digits, so a bracketed year such as ``[2024]`` is left alone. These
are not markers: anything inside inline code or a fenced code block, and link
text (a bracket immediately followed by ``(``, as in ``[1](url)``). Resolved
runs are rewritten to the canonical ``[1][2]`` form, the only form the
frontend turns into links.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass
from typing import Any, NamedTuple

# A cited range wider than this ("[1-300]") is not a citation.
_MAX_RANGE = 20

_NUMBER = r"\d{1,3}(?:\s*[-–]\s*\d{1,3})?"
_BRACKET = rf"\[\s*{_NUMBER}(?:\s*,\s*{_NUMBER})*\s*\](?!\()"
_RUN_RE = re.compile(rf"(?P<lead>[ \t]*)(?P<run>{_BRACKET}(?:[ \t]*{_BRACKET})*)")
# How gpt-oss models are trained to cite, whatever the prompt asks: 【2】, 【2†L5-L8】.
_NATIVE_MARKER_RE = re.compile(
    rf"【\s*({_NUMBER}(?:\s*,\s*{_NUMBER})*)\s*(?:†[^】]*)?】"
)
_RUN_NUMBER_RE = re.compile(r"(\d{1,3})(?:\s*[-–]\s*(\d{1,3}))?")

_FENCE_OPEN_RE = re.compile(r" {0,3}(`{3,}|~{3,})")
_BACKTICK_RUN_RE = re.compile(r"`+")
_BLANK_LINE_RE = re.compile(r"(\n[ \t]*\n)")


class DocumentRef(NamedTuple):
    """The relational facts a citation needs about one document."""

    id: int
    title: str
    # "No longer in force: replaced by ..." or "Amended by ...", else "".
    law_note: str = ""


@dataclass(frozen=True, slots=True)
class Excerpt:
    """One numbered block of context given to the answer model."""

    number: int
    title: str
    source_url: str | None
    document_id: int | None
    page: int | None
    page_end: int | None
    texts: tuple[str, ...]
    law_note: str = ""

    def header(self) -> str:
        title = self.title or "Untitled document"
        if self.page is None:
            return f"[{self.number}] {title}"
        if self.page_end is None:
            return f"[{self.number}] {title} (page {self.page})"
        return f"[{self.number}] {title} (pages {self.page}-{self.page_end})"


@dataclass(frozen=True, slots=True)
class Citation:
    """One entry of an answer's citation list; ``n`` is the marker number."""

    n: int
    document_id: int | None
    title: str
    source_url: str | None
    page: int | None
    page_end: int | None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# ── Building excerpts ─────────────────────────────────────────────────────────


def chunk_metadata(chunk: object) -> dict:
    metadata = getattr(chunk, "metadata", None)
    if metadata is None and isinstance(chunk, dict):
        metadata = chunk.get("metadata")
    return metadata if isinstance(metadata, dict) else {}


def chunk_text(chunk: object) -> str:
    if hasattr(chunk, "page_content"):
        return chunk.page_content or ""
    if isinstance(chunk, dict):
        return chunk.get("text") or chunk.get("page_content") or ""
    return str(chunk)


def _positive_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, int) and value >= 1:
        return value
    return None


def page_span(metadata: Mapping) -> tuple[int | None, int | None]:
    """``(page, page_end)`` from chunk metadata; both ``None`` when unknown.

    ``page_end`` is kept only when it is a later page than ``page``.
    """
    page = _positive_int(metadata.get("page"))
    if page is None:
        return None, None
    page_end = _positive_int(metadata.get("page_end"))
    if page_end is None or page_end <= page:
        page_end = None
    return page, page_end


def lookup_documents(source_urls: Iterable[str | None]) -> dict[str, DocumentRef]:
    """The ``Document`` rows behind the given source URLs (one query, sync ORM).

    Chunk metadata only narrows retrieval; the relational row is the
    authority for a citation's document id, title and legal status.
    """
    from documents.models import Document
    from documents.services.law_status import LawBook

    urls = sorted({url for url in source_urls if url})
    if not urls:
        return {}
    rows = Document.objects.filter(source_url__in=urls).values_list(
        "source_url", "id", "title", "filename"
    )
    book = LawBook.load()
    return {
        url: DocumentRef(
            id=doc_id,
            title=title or filename or "",
            law_note=book.status(doc_id).note,
        )
        for url, doc_id, title, filename in rows
    }


def number_excerpts(
    chunks: Iterable[object], documents: Mapping[str, DocumentRef]
) -> list[Excerpt]:
    """Number the chunks that will be given to the model, in retrieval order.

    Chunks with no text are skipped (they never reach the prompt). Chunks
    that point at the same place share the number of the first one.
    """
    order: list[tuple] = []
    grouped: dict[tuple, dict[str, Any]] = {}
    for index, chunk in enumerate(chunks):
        text = chunk_text(chunk)
        if not text.strip():
            continue
        metadata = chunk_metadata(chunk)
        source_url = metadata.get("source_url") or None
        page, page_end = page_span(metadata)
        key = (
            ("url", source_url, page, page_end)
            if source_url
            else ("chunk", index, page, page_end)
        )
        if key not in grouped:
            document = documents.get(source_url) if source_url else None
            title = (
                (document.title if document else "")
                or metadata.get("source_title")
                or metadata.get("source_file")
                or ""
            )
            grouped[key] = {
                "title": str(title),
                "source_url": source_url,
                "document_id": document.id if document else None,
                "page": page,
                "page_end": page_end,
                "law_note": document.law_note if document else "",
                "texts": [],
            }
            order.append(key)
        grouped[key]["texts"].append(text)
    return [
        Excerpt(
            number=number, **{**grouped[key], "texts": tuple(grouped[key]["texts"])}
        )
        for number, key in enumerate(order, start=1)
    ]


def format_context(excerpts: list[Excerpt], *, include_source_url: bool = False) -> str:
    """Render excerpts as the prompt's numbered Context block ('' when empty)."""
    blocks = []
    for excerpt in excerpts:
        lines = [excerpt.header()]
        if excerpt.law_note:
            lines.append(excerpt.law_note)
        if include_source_url and excerpt.source_url:
            lines.append(f"Source: {excerpt.source_url}")
        lines.append("\n\n".join(excerpt.texts))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


# ── Resolving markers ─────────────────────────────────────────────────────────


def _inline_segments(paragraph: str) -> Iterator[tuple[str, bool]]:
    """Split one paragraph into (text, is_code) around inline code spans.

    A backtick run opens a code span only if a run of the same length closes
    it later in the paragraph; an unmatched run is literal text (CommonMark).
    """
    runs = list(_BACKTICK_RUN_RE.finditer(paragraph))
    pos = 0
    i = 0
    while i < len(runs):
        opener = runs[i]
        closer_index = next(
            (
                j
                for j in range(i + 1, len(runs))
                if len(runs[j].group()) == len(opener.group())
            ),
            None,
        )
        if closer_index is None:
            i += 1
            continue
        closer = runs[closer_index]
        yield paragraph[pos : opener.start()], False
        yield paragraph[opener.start() : closer.end()], True
        pos = closer.end()
        i = closer_index + 1
    yield paragraph[pos:], False


def _prose_segments(prose: str) -> Iterator[tuple[str, bool]]:
    for part in _BLANK_LINE_RE.split(prose):
        yield from _inline_segments(part)


def _is_fence_close(line: str, fence: str) -> bool:
    stripped = line.rstrip("\r\n")
    indent = len(stripped) - len(stripped.lstrip(" "))
    body = stripped.strip()
    return indent <= 3 and len(body) >= len(fence) and set(body) == {fence[0]}


def _segments(text: str) -> Iterator[tuple[str, bool]]:
    """Split markdown into (text, is_code) segments, in order.

    Fenced code blocks (an unclosed fence runs to the end) and inline code
    spans are code; everything else is prose.
    """
    prose: list[str] = []
    code: list[str] = []
    fence: str | None = None
    for line in text.splitlines(keepends=True):
        if fence is None:
            match = _FENCE_OPEN_RE.match(line)
            # A backtick fence's opening line holds no other backtick.
            if match and not (match.group(1)[0] == "`" and "`" in line[match.end() :]):
                if prose:
                    yield from _prose_segments("".join(prose))
                    prose = []
                fence = match.group(1)
                code = [line]
            else:
                prose.append(line)
        else:
            code.append(line)
            if _is_fence_close(line, fence):
                yield "".join(code), True
                fence = None
                code = []
    if fence is not None:
        yield "".join(code), True
    elif prose:
        yield from _prose_segments("".join(prose))


def _run_numbers(run: str) -> list[int]:
    numbers: list[int] = []
    for match in _RUN_NUMBER_RE.finditer(run):
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) else start
        if end < start or end - start > _MAX_RANGE:
            continue
        numbers.extend(range(start, end + 1))
    return numbers


def resolve_citations(
    text: str, excerpts: list[Excerpt]
) -> tuple[str, tuple[Citation, ...]]:
    """Rewrite the model's markers to dense citation numbers.

    Returns the corrected text and the citation list, numbered ``1..m`` in
    order of first appearance. Markers naming no excerpt are removed along
    with the space before them; duplicate numbers in one run collapse.
    """
    by_number = {excerpt.number: excerpt for excerpt in excerpts}
    assigned: dict[int, int] = {}
    citations: list[Citation] = []

    def replace(match: re.Match) -> str:
        dense: list[int] = []
        for number in _run_numbers(match.group("run")):
            excerpt = by_number.get(number)
            if excerpt is None:
                continue
            n = assigned.get(excerpt.number)
            if n is None:
                n = len(citations) + 1
                assigned[excerpt.number] = n
                citations.append(
                    Citation(
                        n=n,
                        document_id=excerpt.document_id,
                        title=excerpt.title,
                        source_url=excerpt.source_url,
                        page=excerpt.page,
                        page_end=excerpt.page_end,
                    )
                )
            if n not in dense:
                dense.append(n)
        if not dense:
            return ""
        return match.group("lead") + "".join(f"[{n}]" for n in sorted(dense))

    out = [
        segment
        if is_code
        else _RUN_RE.sub(replace, _NATIVE_MARKER_RE.sub(r"[\1]", segment))
        for segment, is_code in _segments(text)
    ]
    return "".join(out), tuple(citations)


def strip_citation_markers(text: str) -> str:
    """Remove every citation marker (code and link text stay untouched).

    Used on stored answers replayed as chat history: their numbers belong to
    an earlier turn's excerpts and would mislead the model.
    """
    return resolve_citations(text, [])[0]
