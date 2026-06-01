from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PdfSeed:
    category: str
    url: str


PDF_HARVEST_SEEDS: tuple[PdfSeed, ...] = (
    PdfSeed("Proclamation", "https://nbe.gov.et/mandates/proclamation/"),
    PdfSeed("Regulation", "https://nbe.gov.et/mandates/regulation/"),
    PdfSeed("Directives", "https://nbe.gov.et/mandates/directives/"),
    PdfSeed("Guidelines", "https://nbe.gov.et/mandates/guidelines/"),
    PdfSeed("Public Notice", "https://nbe.gov.et/public-notice-2/"),
    PdfSeed("Forms", "https://nbe.gov.et/forms/"),
    PdfSeed("Announcements", "https://nbe.gov.et/announcements/"),
    PdfSeed(
        "Quarterly Bulletin",
        "https://nbe.gov.et/publications-statistics/statistics/quarterly-bulletin/",
    ),
    PdfSeed(
        "Annual Report",
        "https://nbe.gov.et/publications-statistics/statistics/annual-report/",
    ),
    PdfSeed(
        "Birritu Magazine",
        "https://nbe.gov.et/publications-statistics/publications/birritu-magazine/",
    ),
    PdfSeed("Financial Stability Report", "https://nbe.gov.et/fsr/"),
)
