"""Simple token estimation and re-chunking helpers.

These are intentionally light-weight. For production accuracy, replace
`estimate_tokens` with the model/tokenizer-specific implementation.
"""

from __future__ import annotations

from typing import List


def estimate_tokens(text: str) -> int:
    """Rough token estimate: 1 token ≈ 4 characters.

    This is a heuristic fallback. Prefer using the model tokenizer when
    available for accurate counts.
    """
    if not text:
        return 0
    return max(1, len(text) // 4)


def split_text_by_token_limit(
    text: str, max_tokens: int, overlap_tokens: int = 50
) -> List[str]:
    """Split `text` into chunks that estimate <= `max_tokens` tokens.

    This uses a simple paragraph/character fallback split. It preserves
    chunk overlap for retrieval recall.
    """
    if estimate_tokens(text) <= max_tokens:
        return [text]

    paragraphs = [p for p in text.split("\n\n") if p.strip()]
    chunks: List[str] = []
    current = ""

    def tokens_of(s: str) -> int:
        return estimate_tokens(s)

    for p in paragraphs:
        if not current:
            current = p
            continue

        cand = current + "\n\n" + p
        if tokens_of(cand) <= max_tokens:
            current = cand
            continue

        # current is full; emit it
        chunks.append(current.strip())
        current = p

    if current:
        chunks.append(current.strip())

    # Final pass: ensure none exceed limit; if they do, split by character
    safe_chunks: List[str] = []
    for c in chunks:
        if estimate_tokens(c) <= max_tokens:
            safe_chunks.append(c)
            continue
        # fallback: split into roughly equal character slices
        avg_chars = max(2000, (len(c) // max(1, estimate_tokens(c) // max_tokens)))
        for i in range(0, len(c), avg_chars):
            safe_chunks.append(c[i : i + avg_chars])

    # Add small overlap between consecutive chunks
    if overlap_tokens > 0 and len(safe_chunks) > 1:
        overlapped: List[str] = []
        for i, s in enumerate(safe_chunks):
            if i == 0:
                overlapped.append(s)
                continue
            # append overlap from previous
            prev = overlapped[-1]
            # approximate overlap by characters
            overlap_chars = overlap_tokens * 4
            prefix = prev[-overlap_chars:]
            overlapped.append(prefix + "\n\n" + s)
        return overlapped

    return safe_chunks
