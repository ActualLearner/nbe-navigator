"""In-house text splitter replacing LangChain's RecursiveCharacterTextSplitter.

Recursively splits text on separators with target chunk size and chunk overlap.
"""

from __future__ import annotations

from typing import Any, Sequence

from core.document import Chunk


class RecursiveCharacterTextSplitter:
    """Splits text into chunks of specified size with overlap."""

    def __init__(
        self,
        chunk_size: int = 1000,
        chunk_overlap: int = 100,
        separators: Sequence[str] | None = None,
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = list(separators) if separators else ["\n\n", "\n", " ", ""]

    def split_text(self, text: str) -> list[str]:
        """Split a single text string into chunk strings."""
        if not text:
            return []
        return self._split(text, self.separators)

    def _split(self, text: str, separators: list[str]) -> list[str]:
        final_chunks: list[str] = []
        separator = separators[-1]
        new_separators = []

        for i, sep in enumerate(separators):
            if sep == "":
                separator = ""
                break
            if sep in text:
                separator = sep
                new_separators = separators[i + 1 :]
                break

        splits = text.split(separator) if separator else list(text)
        good_splits: list[str] = []

        for s in splits:
            if not s:
                continue
            if len(s) < self.chunk_size:
                good_splits.append(s)
            else:
                if good_splits:
                    merged = self._merge_splits(good_splits, separator)
                    final_chunks.extend(merged)
                    good_splits = []
                if not new_separators:
                    final_chunks.append(s[: self.chunk_size])
                else:
                    sub_chunks = self._split(s, new_separators)
                    final_chunks.extend(sub_chunks)

        if good_splits:
            merged = self._merge_splits(good_splits, separator)
            final_chunks.extend(merged)

        return final_chunks

    def _merge_splits(self, splits: list[str], separator: str) -> list[str]:
        separator_len = len(separator)
        docs: list[str] = []
        current_doc: list[str] = []
        total = 0

        for d in splits:
            _len = len(d)
            if (
                total + _len + (separator_len if len(current_doc) > 0 else 0)
                > self.chunk_size
            ):
                if total > 0:
                    doc = separator.join(current_doc)
                    if doc:
                        docs.append(doc)
                    while total > self.chunk_overlap or (
                        total + _len + (separator_len if len(current_doc) > 0 else 0)
                        > self.chunk_size
                        and total > 0
                    ):
                        total -= len(current_doc[0]) + (
                            separator_len if len(current_doc) > 1 else 0
                        )
                        current_doc = current_doc[1:]
                current_doc.append(d)
                total += _len + (separator_len if len(current_doc) > 1 else 0)
            else:
                current_doc.append(d)
                total += _len + (separator_len if len(current_doc) > 1 else 0)

        doc = separator.join(current_doc)
        if doc:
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
