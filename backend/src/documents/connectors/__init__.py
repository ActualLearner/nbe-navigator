"""Source connector registry.

A connector is code that discovers documents for one ``Source`` row. The
registry maps ``Source.slug -> connector class`` so the pipeline and CLI
only ever work with :class:`Connector` instances and their yielded
:class:`DiscoveredItem` objects — they never know which scraping strategy
ran (D1, D8).
"""

from __future__ import annotations

from documents.connectors.base import Connector, DiscoveredItem, WordPressConnector
from documents.connectors.ecma import EcmaConnector
from documents.connectors.esx import ESXConnector
from documents.connectors.mor import MoRConnector
from documents.connectors.nbe import NbeHtmlPagesConnector, NbePdfConnector

__all__ = [
    "CONNECTOR_REGISTRY",
    "Connector",
    "DiscoveredItem",
    "EcmaConnector",
    "ESXConnector",
    "MoRConnector",
    "NbeHtmlPagesConnector",
    "NbePdfConnector",
    "WordPressConnector",
    "active_connectors",
    "get_connector",
    "get_connectors",
]

# One source may run several connectors under one slug (D8): NBE's PDF
# listing connector plus its informational HTML pages connector (#70). The
# first class is the primary; ``get_connector`` keeps returning it so
# single-connector callers are unaffected.
CONNECTOR_REGISTRY: dict[str, tuple[type[Connector], ...]] = {
    NbePdfConnector.slug: (NbePdfConnector, NbeHtmlPagesConnector),
    ESXConnector.slug: (ESXConnector,),
    EcmaConnector.slug: (EcmaConnector,),
    MoRConnector.slug: (MoRConnector,),
}


def get_connector(slug: str, **kwargs) -> Connector:
    """Instantiate the primary connector registered for ``slug``.

    Raises ``ValueError`` for slugs with no registered connector (e.g. an
    active Source row whose connector ticket has not landed yet).
    """
    try:
        connector_classes = CONNECTOR_REGISTRY[slug]
    except KeyError:
        raise ValueError(f"No connector registered for source slug {slug!r}.") from None
    return connector_classes[0](**kwargs)


def get_connectors(slug: str, **kwargs) -> list[Connector]:
    """Every connector registered for ``slug``, in registry order."""
    try:
        connector_classes = CONNECTOR_REGISTRY[slug]
    except KeyError:
        raise ValueError(f"No connector registered for source slug {slug!r}.") from None
    return [connector_class(**kwargs) for connector_class in connector_classes]


def active_connectors(**kwargs) -> list[Connector]:
    """Connectors for every active Source row that has a registered connector.

    Used by ``sync_docs --all``: iterating the registry (not the Source
    table) means an active Source without a connector yet — esx/ecma/mor
    in M1 — is simply skipped instead of erroring. Sources with several
    connectors yield all of them (#70).
    """
    from documents.models import Source

    active_slugs = set(
        Source.objects.filter(active=True).values_list("slug", flat=True)
    )
    connectors: list[Connector] = []
    for slug, connector_classes in CONNECTOR_REGISTRY.items():
        if slug not in active_slugs:
            continue
        connectors.extend(
            connector_class(**kwargs) for connector_class in connector_classes
        )
    return connectors
