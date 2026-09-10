"""Per-tier answer-model resolution (D35).

The tier lives on ``User.tier`` (admin-assigned in v2); ``MODEL_TIERS``
maps tier → answer-LLM identifier. Resolution is fail-safe: a tier that is
missing from the mapping (or an unknown value) falls back to ``free``'s
model, and a missing ``free`` key falls back to ``settings.GROQ_MODEL``.
Embeddings are untouched — they stay uniform across tiers (D35).
"""

from __future__ import annotations

from django.conf import settings

DEFAULT_TIER = "free"


def resolve_answer_model(user) -> str:
    """Return the answer-model id for ``user``'s tier (never raises)."""
    tier = getattr(user, "tier", None) or DEFAULT_TIER
    tiers = getattr(settings, "MODEL_TIERS", {}) or {}
    if tier in tiers:
        return tiers[tier]
    return tiers.get(DEFAULT_TIER) or settings.GROQ_MODEL
