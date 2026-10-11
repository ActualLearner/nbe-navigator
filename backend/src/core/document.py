"""Chunk dataclass representing a text slice from a document.

Replaces LangChain's LCDocument with a clean, in-house representation.
Preserves page_content (alias content) and metadata dictionary interface.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Chunk:
    page_content: str
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def content(self) -> str:
        """Alias for page_content for backward compatibility."""
        return self.page_content

    @content.setter
    def content(self, value: str) -> None:
        self.page_content = value

    def to_dict(self) -> dict[str, Any]:
        return {
            "page_content": self.page_content,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Chunk:
        content = (
            data.get("page_content") or data.get("content") or data.get("text") or ""
        )
        metadata = data.get("metadata") or {}
        return cls(page_content=content, metadata=metadata)
