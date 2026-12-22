"""Ministry of Revenue connector — JSON API at mor.gov.et/website-api (D8).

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
- **API moved (Nov 2026)**: the site rebuild moved the API from ``/api`` (now
  "Cannot GET", 404 since 2026-11-09) to ``/website-api``; the endpoint names
  and fields are unchanged. The new base URL is in the SPA bundle's axios
  ``baseURL`` (``/assets/index-*.js``), which is where to look if it moves again.
"""

import logging
import re
from dataclasses import replace
from typing import ClassVar

import requests
import urllib3
from urllib3.exceptions import InsecureRequestWarning

from .base import ApiSeed, DiscoveredItem, HarvestSession, RestApiConnector

logger = logging.getLogger(__name__)

# The broken chain is a known property of mor.gov.et's hosting, not a MITM.
# Suppressed at module scope: the connector's whole session is verify=False.
urllib3.disable_warnings(InsecureRequestWarning)

MOR_API_BASE = "https://www.mor.gov.et/website-api"
MOR_HOST = "www.mor.gov.et"
NEWSPAPERS = "news-papers"


def _issue(item: dict) -> str:
    """ "No. 201, 2019 E.C." for an issue of a newspaper, whose title never says it.

    The number comes from the file name and the year from the description
    ("201/2019"): each has typing mistakes where the other is right.
    """
    description = item.get("description") or ""
    file_name = str(item.get("pdfFile") or "").rpartition("-pdf-")[2]
    number = re.search(r"(?<!\d)\d{1,3}(?!\d)", file_name) or re.match(
        r"\d{1,3}(?!\d)", description
    )
    year = re.search(r"/\s*(20\d\d)\s*$", description) or re.search(
        r"(?<!\d)(20\d\d)(?!\d)", file_name
    )
    if not number:
        return ""
    return f"No. {number[0]}, {year[1]} E.C." if year else f"No. {number[0]}"


class MorApiSession(HarvestSession):
    """Harvest session plus JSON-negotiation header for the MoR API."""

    def __init__(self):
        super().__init__()
        self.headers.update({"Accept": "application/json"})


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
        # Without a date: "printedDate" is the day of the upload, 2026 for a 2001
        # E.C. issue.
        ApiSeed(NEWSPAPERS, "Gazette"),
        ApiSeed("magazines", "Magazines"),
        ApiSeed("brochures", "Brochures"),
        ApiSeed("reports", "Reports"),
        ApiSeed("plans", "Plans"),
    )

    url_field = "pdfFile"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Swap in the verify=False session AFTER the base constructor built
        # the default one, preserving its headers (User-Agent).
        headers = self.session.headers.copy()
        self.session = MorApiSession()
        self.session.headers.update(headers)
        self.session.headers.update({"Accept": "application/json"})

    def map_item(self, seed: ApiSeed, item: dict) -> DiscoveredItem | None:
        mapped = super().map_item(seed, item)
        if mapped and seed.path == NEWSPAPERS and (issue := _issue(item)):
            return replace(mapped, title=f"{mapped.title} ({issue})")
        return mapped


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
