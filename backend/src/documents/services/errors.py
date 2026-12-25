from __future__ import annotations


class DailyQuotaError(RuntimeError):
    """Raised when the embedding provider signals a daily quota exhaustion."""


class EmbeddingDeferred(RuntimeError):
    """The document does not fit today's remaining embedding chunk budget."""


class EmbeddingTooLarge(RuntimeError):
    """The document has more chunks than the whole daily embedding budget."""


class NotADocumentError(ValueError):
    """What an institution's site served under a file's address can't be read."""


__all__ = [
    "DailyQuotaError",
    "EmbeddingDeferred",
    "EmbeddingTooLarge",
    "NotADocumentError",
]
