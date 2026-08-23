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
    },
    "ecma": {
        "name": "Ethiopian Capital Market Authority",
        "institution": "Ethiopian Capital Market Authority",
        "homepage_url": "https://ecma.gov.et/",
        "active": True,
    },
    "mor": {
        "name": "Ministry of Revenue",
        "institution": "Ministry of Revenue",
        "homepage_url": "https://www.mor.gov.et/",
        "active": True,
    },
}


def source(slug: str = Source.NBE_SLUG) -> Source:
    return Source.objects.get_or_create(slug=slug, defaults=SOURCE_DEFAULTS[slug])[0]


def seed_sources() -> None:
    for slug in SOURCE_DEFAULTS:
        source(slug)


def create_document(**kwargs) -> Document:
    kwargs.setdefault("source", source())
    kwargs.setdefault("doc_kind", Document.DocKind.FILE)
    return Document.objects.create(**kwargs)
