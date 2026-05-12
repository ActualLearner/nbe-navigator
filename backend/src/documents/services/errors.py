from __future__ import annotations


class DailyQuotaError(RuntimeError):
    """Raised when the embedding provider signals a daily quota exhaustion."""


__all__ = ["DailyQuotaError"]
