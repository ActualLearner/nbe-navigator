"""Deep lookup over active Sources' declared category vocabularies (#95).

The single seam between connector-declared vocabulary data (each connector
owns its ``*_CATEGORY_VOCAB`` next to its seeds, synced into the Source row)
and consumers such as chat's question signals. Deliberately uncached: the
table is tiny, the lookup runs once per chat question, and a process-level
cache would leak vocabulary state across tests.
"""

from __future__ import annotations

from typing import Any

from documents.models import Source


def active_category_vocab() -> tuple[dict[str, Any], ...]:
    """Return all recognized ``{name, aliases}`` entries across active Sources.

    Entries are deduplicated by name (first active declaration wins) so a
    category name always maps to exactly one recognition entry.
    """
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    for source in Source.objects.filter(active=True).order_by("slug"):
        for entry in source.category_vocab or []:
            name = entry.get("name")
            if not name or name in seen:
                continue
            seen.add(name)
            entries.append({"name": name, "aliases": list(entry.get("aliases", []))})
    return tuple(entries)
