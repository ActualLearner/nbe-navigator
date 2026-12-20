"""In-house text splitter replacing LangChain's RecursiveCharacterTextSplitter.

Recursively splits text on separators with target chunk size and chunk overlap,
matching the character splitting and whitespace stripping semantics.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from core.document import Chunk


def _split_text_with_regex(
    text: str, separator: str, keep_separator: bool = True
) -> list[str]:
    if separator:
        if keep_separator:
            splits_ = re.split(f"({separator})", text)
            splits = [splits_[0]]
            for i in range(1, len(splits_), 2):
                if i + 1 < len(splits_):
                    splits.append(splits_[i] + splits_[i + 1])
                else:
                    splits.append(splits_[i])
        else:
            splits = re.split(separator, text)
    else:
        splits = list(text)
    return [s for s in splits if s]


class RecursiveCharacterTextSplitter:
    """Splits text into chunks of specified size with overlap."""

    def __init__(
        self,
        chunk_size: int = 1000,
        chunk_overlap: int = 100,
        separators: Sequence[str] | None = None,
        keep_separator: bool = True,
        strip_whitespace: bool = True,
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = list(separators) if separators else ["\n\n", "\n", " ", ""]
        self.keep_separator = keep_separator
        self.strip_whitespace = strip_whitespace

    def split_text(self, text: str) -> list[str]:
        """Split a single text string into chunk strings."""
        if not text:
            return []
        return self._split_text(text, self.separators)

    def _join_docs(self, docs: list[str], separator: str) -> str | None:
        text = separator.join(docs)
        if self.strip_whitespace:
            text = text.strip()
        return text or None

    def _split_text(self, text: str, separators: list[str]) -> list[str]:
        final_chunks: list[str] = []
        separator = separators[-1]
        new_separators = []

        for i, s_ in enumerate(separators):
            sep_regex = re.escape(s_) if s_ else ""
            if not s_:
                separator = s_
                break
            if re.search(sep_regex, text):
                separator = s_
                new_separators = separators[i + 1 :]
                break

        sep_pattern = re.escape(separator) if separator else ""
        splits = _split_text_with_regex(
            text, sep_pattern, keep_separator=self.keep_separator
        )

        good_splits: list[str] = []
        separator_ = "" if self.keep_separator else separator
        for s in splits:
            if len(s) < self.chunk_size:
                good_splits.append(s)
            else:
                if good_splits:
                    merged = self._merge_splits(good_splits, separator_)
                    final_chunks.extend(merged)
                    good_splits = []
                if not new_separators:
                    final_chunks.append(s)
                else:
                    sub_chunks = self._split_text(s, new_separators)
                    final_chunks.extend(sub_chunks)

        if good_splits:
            merged = self._merge_splits(good_splits, separator_)
            final_chunks.extend(merged)

        return final_chunks

    def _merge_splits(self, splits: list[str], separator: str) -> list[str]:
        separator_len = len(separator)
        docs: list[str] = []
        current_doc: list[str] = []
        total = 0

        for d in splits:
            len_ = len(d)
            if (
                total + len_ + (separator_len if len(current_doc) > 0 else 0)
                > self.chunk_size
            ):
                if len(current_doc) > 0:
                    doc = self._join_docs(current_doc, separator)
                    if doc is not None:
                        docs.append(doc)
                    while total > self.chunk_overlap or (
                        total + len_ + (separator_len if len(current_doc) > 0 else 0)
                        > self.chunk_size
                        and total > 0
                    ):
                        total -= len(current_doc[0]) + (
                            separator_len if len(current_doc) > 1 else 0
                        )
                        current_doc = current_doc[1:]
            current_doc.append(d)
            total += len_ + (separator_len if len(current_doc) > 1 else 0)

        doc = self._join_docs(current_doc, separator)
        if doc is not None:
            docs.append(doc)
        return docs

    def create_documents(
        self,
        texts: list[str],
        metadatas: list[dict[str, Any]] | None = None,
    ) -> list[Chunk]:
        """Create Chunk objects from texts and metadata."""
        chunks: list[Chunk] = []
        for i, text in enumerate(texts):
            meta = metadatas[i].copy() if metadatas and i < len(metadatas) else {}
            for chunk_str in self.split_text(text):
                chunks.append(Chunk(page_content=chunk_str, metadata=meta.copy()))
        return chunks
