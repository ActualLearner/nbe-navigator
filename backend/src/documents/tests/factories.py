from documents.connectors.ecma import ECMA_CATEGORY_VOCAB
from documents.connectors.esx import ESX_CATEGORY_VOCAB
from documents.connectors.mor import MOR_CATEGORY_VOCAB
from documents.connectors.nbe import NBE_CATEGORY_VOCAB
from documents.models import Document, Source

SOURCE_DEFAULTS = {
    "nbe": {
        "name": "National Bank of Ethiopia",
        "institution": "National Bank of Ethiopia",
        "homepage_url": "https://nbe.gov.et/",
        "active": True,
        "category_vocab": list(NBE_CATEGORY_VOCAB),
    },
    "esx": {
        "name": "Ethiopian Securities Exchange",
        "institution": "Ethiopian Securities Exchange",
        "homepage_url": "https://esx.et/",
        "active": True,
        "category_vocab": list(ESX_CATEGORY_VOCAB),
    },
    "ecma": {
        "name": "Ethiopian Capital Market Authority",
        "institution": "Ethiopian Capital Market Authority",
        "homepage_url": "https://ecma.gov.et/",
        "active": True,
        "category_vocab": list(ECMA_CATEGORY_VOCAB),
    },
    "mor": {
        "name": "Ministry of Revenue",
        "institution": "Ministry of Revenue",
        "homepage_url": "https://www.mor.gov.et/",
        "active": True,
        "category_vocab": list(MOR_CATEGORY_VOCAB),
    },
}


def source(slug: str = Source.NBE_SLUG) -> Source:
    return Source.objects.get_or_create(slug=slug, defaults=SOURCE_DEFAULTS[slug])[0]


def seed_sources() -> None:
    """The sources as migrations create them; a flush deletes those rows."""
    for slug in SOURCE_DEFAULTS:
        source(slug)


def create_document(**kwargs) -> Document:
    kwargs.setdefault("source", source())
    kwargs.setdefault("doc_kind", Document.DocKind.FILE)
    if kwargs["doc_kind"] == Document.DocKind.FILE:
        # Read, and without a text layer. None says that nobody has read it yet.
        kwargs.setdefault("extracted_markdown", "")
    return Document.objects.create(**kwargs)
