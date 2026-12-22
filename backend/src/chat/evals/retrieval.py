"""Does search put the passage that answers a question in front of the model?

Each case has a question, the documents that answer it, and a pattern that only the
right passage matches. Finding the document but another page of it is not enough.
"""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from core.document import Chunk

CASES_PATH = Path(__file__).with_name("retrieval_cases.json")


@dataclass(frozen=True)
class RetrievalCase:
    id: str
    kind: str
    question: str
    expected: tuple[str, ...]
    passage: str

    def is_document(self, chunk: Chunk) -> bool:
        return chunk.metadata.get("source_url") in self.expected

    def is_passage(self, chunk: Chunk) -> bool:
        text = " ".join(chunk.page_content.split())
        return self.is_document(chunk) and bool(re.search(self.passage, text, re.I))


@dataclass(frozen=True)
class CaseResult:
    """1-based ranks of the first right document and passage; None when absent."""

    case: RetrievalCase
    document_rank: int | None
    passage_rank: int | None


def load_cases() -> list[RetrievalCase]:
    return [
        RetrievalCase(**{**raw, "expected": tuple(raw["expected"])})
        for raw in json.loads(CASES_PATH.read_text(encoding="utf-8"))
    ]


def _first(matches: Iterable[bool]) -> int | None:
    return next((rank for rank, match in enumerate(matches, 1) if match), None)


async def run_cases(
    cases: Iterable[RetrievalCase], search: Callable[[str], Awaitable[list[Chunk]]]
) -> list[CaseResult]:
    results = []
    for case in cases:
        chunks = await search(case.question)
        results.append(
            CaseResult(
                case=case,
                document_rank=_first(case.is_document(chunk) for chunk in chunks),
                passage_rank=_first(case.is_passage(chunk) for chunk in chunks),
            )
        )
    return results
