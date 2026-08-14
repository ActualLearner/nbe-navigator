"""Source connector registry.

A connector is code that discovers documents for one ``Source`` row. The
registry maps ``Source.slug -> connector class`` so the pipeline and CLI
only ever work with :class:`Connector` instances and their yielded
:class:`DiscoveredItem` objects — they never know which scraping strategy
ran (D1, D8).
"""

from __future__ import annotations

from documents.connectors.base import Connector, DiscoveredItem, WordPressConnector
from documents.connectors.nbe import NbePdfConnector

__all__ = [
    "CONNECTOR_REGISTRY",
    "Connector",
    "DiscoveredItem",
    "NbePdfConnector",
    "WordPressConnector",
    "active_connectors",
    "get_connector",
]

CONNECTOR_REGISTRY: dict[str, type[Connector]] = {
    NbePdfConnector.slug: NbePdfConnector,
}


def get_connector(slug: str, **kwargs) -> Connector:
    """Instantiate the connector registered for ``slug``.

    Raises ``ValueError`` for slugs with no registered connector (e.g. an
    active Source row whose connector ticket has not landed yet).
    """
    try:
        connector_class = CONNECTOR_REGISTRY[slug]
    except KeyError:
        raise ValueError(f"No connector registered for source slug {slug!r}.") from None
    return connector_class(**kwargs)


def active_connectors(**kwargs) -> list[Connector]:
    """Connectors for every active Source row that has a registered connector.

    Used by ``sync_docs --all``: iterating the registry (not the Source
    table) means an active Source without a connector yet — esx/ecma/mor
    in M1 — is simply skipped instead of erroring.
    """
    from documents.models import Source

    active_slugs = set(
        Source.objects.filter(active=True).values_list("slug", flat=True)
    )
    return [
        connector_class(**kwargs)
        for slug, connector_class in CONNECTOR_REGISTRY.items()
        if slug in active_slugs
    ]
