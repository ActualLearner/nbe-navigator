"""Ministry of Revenue connector — JSON API at mor.gov.et/api (D8).

The MoR site is a React SPA with an open JSON API; documents are fetched
from typed endpoints (proclamations, directives, regulations, forms,
gazette, ...) rather than scraped from HTML.

Quirks documented for future maintainers:

- **Broken TLS chain**: mor.gov.et serves an incomplete certificate chain.
  The connector's session disables verification for this host only; every
  other host keeps normal verification.
- **Mojibake file URLs**: PDF paths contain double-encoded UTF-8 (e.g.
  ``á áµá¨á°á``). They are percent-encoded at discovery time so
  registration, dedupe, and download all use one consistent, fetchable form.
- **Broken canonical endpoints**: ``/custom-proclamations`` and
  ``/custom-regulations`` return HTTP 500; customs proclamations come from
  ``/recent-custom-proclamations-regulations`` instead. Customs regulations
  are skipped entirely.
- **/other-documents is skipped**: its ``pdfFile`` fields are inline base64
  (~200 MB responses). /draft-laws is currently empty.
- ``year`` fields are Ethiopian-calendar years — never used as upload dates.
"""

import dataclasses
import logging
from typing import ClassVar
from urllib.parse import quote as urlquote

import requests
import urllib3
from urllib3.exceptions import InsecureRequestWarning

from .base import ApiSeed, RestApiConnector

logger = logging.getLogger(__name__)

# The broken chain is a known property of mor.gov.et's hosting, not a MITM.
# Suppressed at module scope: the connector's whole session is verify=False.
urllib3.disable_warnings(InsecureRequestWarning)

MOR_API_BASE = "https://www.mor.gov.et/api"
MOR_HOST = "www.mor.gov.et"


class MorApiSession(requests.Session):
    """Session that skips verification for mor.gov.et only."""

    def request(self, method, url, **kwargs):  # noqa: D102
        if MOR_HOST in url:
            kwargs.setdefault("verify", False)
        return super().request(method, url, **kwargs)


class MoRConnector(RestApiConnector):
    """Ministry of Revenue laws, forms, and publications via JSON API."""

    slug: ClassVar[str] = "mor"
    base_url = MOR_API_BASE

    session_class: ClassVar[type[requests.Session]] = MorApiSession

    api_seeds: ClassVar[tuple[ApiSeed, ...]] = (
        ApiSeed(
            "domestic-proclamations",
            "Domestic Proclamations",
            category_field="ProclamationCategory",
        ),
        ApiSeed(
            "domestic-directives",
            "Domestic Directives",
            category_field="DirectiveCategory",
        ),
        ApiSeed(
            "domestic-regulations",
            "Domestic Regulations",
            category_field="RegulationCategory",
        ),
        ApiSeed(
            "custom-directives",
            "Customs Directives",
            category_field="CustomDirectiveCategory",
        ),
        ApiSeed(
            "recent-custom-proclamations-regulations",
            "Customs Proclamations",
            category_field="ProclamationCategory",
        ),
        ApiSeed("forms", "Forms", category_field="FormCategory"),
        ApiSeed("news-papers", "Gazette", date_field="printedDate"),
        ApiSeed("magazines", "Magazines"),
        ApiSeed("brochures", "Brochures"),
        ApiSeed("reports", "Reports"),
        ApiSeed("plans", "Plans"),
    )

    url_field = "pdfFile"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.session.headers.update({"Accept": "application/json"})

    def map_item(self, seed, item):
        mapped = super().map_item(seed, item)
        if mapped is None:
            return None
        # MoR file paths contain double-encoded UTF-8 (mojibake). Percent-
        # encode once here so registration, dedupe, and download all share
        # one consistent, fetchable URL form.
        return dataclasses.replace(
            mapped, source_url=urlquote(mapped.source_url, safe=":/?&=")
        )


# Category vocabulary for the mor Source row (English names as they appear in
# the API's engName fields, plus the parent type labels used as defaults).
MOR_CATEGORY_VOCAB = [
    {"name": name, "aliases": aliases}
    for name, aliases in [
        ("Domestic Proclamations", ["proclamation"]),
        ("Domestic Directives", ["directive"]),
        ("Domestic Regulations", ["regulation"]),
        ("Customs Proclamations", ["customs proclamation"]),
        ("Customs Directives", ["customs directive"]),
        ("Forms", ["form", "tax form"]),
        ("Gazette", ["gazette", "gebre lelemat", "news paper"]),
        ("Magazines", ["magazine"]),
        ("Brochures", ["brochure"]),
        ("Reports", ["report", "performance report"]),
        ("Plans", ["plan", "strategic plan"]),
        ("Federal Income Tax Proclamation", ["income tax"]),
        ("Value Addede Tax Proclamation", ["vat", "value added tax"]),
        ("Turn Over Tax Proclamation", ["turnover tax"]),
        ("Excise Tax Proclamation", ["excise"]),
        ("Stamp Duty Proclamation", ["stamp duty"]),
        ("Sharing of Revenue Proclamation", ["revenue sharing"]),
        ("Higher Education Cost Sharing Proclamation", ["higher education"]),
        ("Federal Tax Administration Proclamation", ["tax administration"]),
        ("Excise Tax Directives", ["excise directive"]),
        ("Value Addede Tax Directives", ["vat directive"]),
        ("Income Tax  Directives", ["income tax directive"]),
        ("Customer Complaint Handling Directives", ["complaint"]),
        ("Highr Education Cost Shering Directives", ["higher education directive"]),
        ("Excise Tax Declaration Forms", ["excise declaration"]),
        ("Business Income Tax Declaration", ["business income tax"]),
        ("Withholding Tax Declaration Forms", ["withholding"]),
        ("Tax Identification Number Forms", ["tin"]),
        ("Tax Payers Registration Forms", ["taxpayer registration"]),
        ("Tax Payers Clearance", ["clearance"]),
        ("Value Addede Tax Forms", ["vat form"]),
        ("Reverse Tax Declaration Form", ["reverse tax"]),
    ]
]

# MoR's own spellings are inconsistent ("Value Addede", "Highr Education
# Cost Shering") — they are kept verbatim because Document.category must
# match what the connector assigns, and the aliases above absorb the common
# user phrasings.
