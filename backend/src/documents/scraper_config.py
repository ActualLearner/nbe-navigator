from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PdfSeed:
    category: str
    url: str


@dataclass(frozen=True, slots=True)
class HtmlSeed:
    category: str
    title: str
    url: str


PDF_HARVEST_SEEDS: tuple[PdfSeed, ...] = (
    PdfSeed("Proclamation", "https://nbe.gov.et/mandates/proclamation/"),
    PdfSeed("Regulation", "https://nbe.gov.et/mandates/regulation/"),
    PdfSeed("Directives", "https://nbe.gov.et/mandates/directives/"),
    PdfSeed("Guidelines", "https://nbe.gov.et/mandates/guidelines/"),
    PdfSeed("Public Notice", "https://nbe.gov.et/public-notice-2/"),
    PdfSeed("Forms", "https://nbe.gov.et/forms/"),
    PdfSeed("Announcements", "https://nbe.gov.et/announcements/"),
    PdfSeed("Quarterly Bulletin", "https://nbe.gov.et/publications-statistics/statistics/quarterly-bulletin/"),
    PdfSeed("Annual Report", "https://nbe.gov.et/publications-statistics/statistics/annual-report/"),
    PdfSeed("Birritu Magazine", "https://nbe.gov.et/publications-statistics/publications/birritu-magazine/"),
    PdfSeed("Financial Stability Report", "https://nbe.gov.et/fsr/"),
)

HTML_CONTENT_SEEDS: tuple[HtmlSeed, ...] = (
    HtmlSeed(
        category="Governance",
        title="Governance of the Bank",
        url="https://nbe.gov.et/about-us/governance-of-the-bank/",
    ),
    HtmlSeed(
        category="News",
        title="All News",
        url="https://nbe.gov.et/all-news/",
    ),
    HtmlSeed(
        category="Monetary Policy Minutes",
        title="Monetary Policy",
        url="https://nbe.gov.et/monetary-policies/",
    ),
    HtmlSeed(
        category="Financial Institutions",
        title="Financial Institutions",
        url="https://nbe.gov.et/financial-institutions/",
    ),
)
