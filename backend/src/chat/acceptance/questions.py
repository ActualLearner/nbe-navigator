import enum
from dataclasses import dataclass, field
from typing import Literal, Optional


class CapabilityClass(enum.Enum):
    COUNT_TOTAL = "COUNT_TOTAL"
    COUNT_CATEGORY = "COUNT_CATEGORY"
    LATEST_EARLIEST = "LATEST_EARLIEST"
    TIME_BOUNDED = "TIME_BOUNDED"
    AVAILABILITY = "AVAILABILITY"
    TOPIC_DISCOVERY = "TOPIC_DISCOVERY"
    SUMMARY = "SUMMARY"
    TARGETED_FACT = "TARGETED_FACT"
    COMPARISON = "COMPARISON"
    SCOPED_FOLLOWUP = "SCOPED_FOLLOWUP"


@dataclass
class AcceptanceQuestion:
    id: str
    text: str
    capability_class: CapabilityClass
    expected_route: Literal["structured", "semantic", "hybrid", "structural_only"]
    expected_categories: list[str] = field(default_factory=list)
    expected_selection: Optional[Literal["latest", "earliest"]] = None
    requires_scope: bool = False
    output_type: Literal[
        "count", "availability", "list", "fact", "summary", "comparison", "scoped"
    ] = "list"


CATALOGUE = [
    # 1. Collection Totals
    AcceptanceQuestion(
        id="q01",
        text="How many documents total has NBE released?",
        capability_class=CapabilityClass.COUNT_TOTAL,
        expected_route="structural_only",
        output_type="count",
    ),
    AcceptanceQuestion(
        id="q02",
        text="How many documents are currently in the NBE Navigator collection?",
        capability_class=CapabilityClass.COUNT_TOTAL,
        expected_route="structural_only",
        output_type="count",
    ),
    AcceptanceQuestion(
        id="q03",
        text="What is the total number of NBE files you have indexed?",
        capability_class=CapabilityClass.COUNT_TOTAL,
        expected_route="structural_only",
        output_type="count",
    ),
    AcceptanceQuestion(
        id="q04",
        text="How large is the document collection?",
        capability_class=CapabilityClass.COUNT_TOTAL,
        expected_route="structural_only",
        output_type="count",
    ),
    AcceptanceQuestion(
        id="q05",
        text="How many official NBE documents can I browse here?",
        capability_class=CapabilityClass.COUNT_TOTAL,
        expected_route="structural_only",
        output_type="count",
    ),
    # 2. Category Counts
    AcceptanceQuestion(
        id="q06",
        text="How many of them are quarterly reports?",
        capability_class=CapabilityClass.COUNT_CATEGORY,
        expected_route="structural_only",
        expected_categories=["Quarterly Bulletin", "Reports"],
        output_type="count",
    ),
    AcceptanceQuestion(
        id="q07",
        text="How many directives are in the collection?",
        capability_class=CapabilityClass.COUNT_CATEGORY,
        expected_route="structural_only",
        expected_categories=["Directives", "Domestic Directives"],
        output_type="count",
    ),
    AcceptanceQuestion(
        id="q08",
        text="What is the number of public notices available?",
        capability_class=CapabilityClass.COUNT_CATEGORY,
        expected_route="structural_only",
        expected_categories=["Public Notice"],
        output_type="count",
    ),
    AcceptanceQuestion(
        id="q09",
        text="How many annual reports has NBE published?",
        capability_class=CapabilityClass.COUNT_CATEGORY,
        expected_route="structural_only",
        expected_categories=["Annual Report", "Reports"],
        output_type="count",
    ),
    AcceptanceQuestion(
        id="q10",
        text="How many financial stability reports do you have?",
        capability_class=CapabilityClass.COUNT_CATEGORY,
        expected_route="structural_only",
        expected_categories=["Financial Stability Report", "Reports"],
        output_type="count",
    ),
    # 3. Latest And Earliest Documents
    AcceptanceQuestion(
        id="q11",
        text="What's the most recently released document?",
        capability_class=CapabilityClass.LATEST_EARLIEST,
        expected_route="structural_only",
        expected_selection="latest",
        output_type="list",
    ),
    AcceptanceQuestion(
        id="q12",
        text="Show me the latest public notice.",
        capability_class=CapabilityClass.LATEST_EARLIEST,
        expected_route="structural_only",
        expected_categories=["Public Notice"],
        expected_selection="latest",
        output_type="list",
    ),
    AcceptanceQuestion(
        id="q13",
        text="What is the newest directive in the collection?",
        capability_class=CapabilityClass.LATEST_EARLIEST,
        expected_route="structural_only",
        expected_categories=["Directives", "Domestic Directives"],
        expected_selection="latest",
        output_type="list",
    ),
    AcceptanceQuestion(
        id="q14",
        text="Which annual report was released most recently?",
        capability_class=CapabilityClass.LATEST_EARLIEST,
        expected_route="structural_only",
        expected_categories=["Annual Report", "Reports"],
        expected_selection="latest",
        output_type="list",
    ),
    AcceptanceQuestion(
        id="q15",
        text="What is the earliest proclamation you have?",
        capability_class=CapabilityClass.LATEST_EARLIEST,
        expected_route="structural_only",
        expected_categories=["Proclamation", "Domestic Proclamations"],
        expected_selection="earliest",
        output_type="list",
    ),
    # 4. Time-Bounded Releases
    AcceptanceQuestion(
        id="q16",
        text="How many documents did NBE release last quarter?",
        capability_class=CapabilityClass.TIME_BOUNDED,
        expected_route="structural_only",
        output_type="count",
    ),
    AcceptanceQuestion(
        id="q17",
        text="Which directives were published last month?",
        capability_class=CapabilityClass.TIME_BOUNDED,
        expected_route="structural_only",
        expected_categories=["Directives", "Domestic Directives"],
        output_type="list",
    ),
    AcceptanceQuestion(
        id="q18",
        text="Show me NBE documents released this year.",
        capability_class=CapabilityClass.TIME_BOUNDED,
        expected_route="structural_only",
        output_type="list",
    ),
    AcceptanceQuestion(
        id="q19",
        text="How many public notices came out in 2024?",
        capability_class=CapabilityClass.TIME_BOUNDED,
        expected_route="structural_only",
        expected_categories=["Public Notice"],
        output_type="count",
    ),
    AcceptanceQuestion(
        id="q20",
        text="What reports were released this quarter?",
        capability_class=CapabilityClass.TIME_BOUNDED,
        expected_route="structural_only",
        output_type="list",
    ),
    # 5. Availability And Exact Lookup
    AcceptanceQuestion(
        id="q21",
        text="Do you have any public notices from 2024?",
        capability_class=CapabilityClass.AVAILABILITY,
        expected_route="structural_only",
        expected_categories=["Public Notice"],
        output_type="availability",
    ),
    AcceptanceQuestion(
        id="q22",
        text="Is the 2023 annual report available?",
        capability_class=CapabilityClass.AVAILABILITY,
        expected_route="structural_only",
        expected_categories=["Annual Report", "Reports"],
        output_type="availability",
    ),
    AcceptanceQuestion(
        id="q23",
        text="Can I find the latest foreign exchange directive here?",
        capability_class=CapabilityClass.AVAILABILITY,
        expected_route="structural_only",
        expected_categories=["Directives", "Domestic Directives"],
        expected_selection="latest",
        output_type="availability",
    ),
    AcceptanceQuestion(
        id="q24",
        text="Do you have a financial stability report from 2022?",
        capability_class=CapabilityClass.AVAILABILITY,
        expected_route="structural_only",
        expected_categories=["Financial Stability Report", "Reports"],
        output_type="availability",
    ),
    AcceptanceQuestion(
        id="q25",
        text="Is there a proclamation about banking business in the collection?",
        capability_class=CapabilityClass.AVAILABILITY,
        expected_route="hybrid",
        expected_categories=["Proclamation", "Domestic Proclamations"],
        output_type="availability",
    ),
    # 6. Topic-Based Document Discovery
    AcceptanceQuestion(
        id="q26",
        text="Which documents mention mobile money?",
        capability_class=CapabilityClass.TOPIC_DISCOVERY,
        expected_route="semantic",
        output_type="list",
    ),
    AcceptanceQuestion(
        id="q27",
        text="Find documents related to foreign exchange.",
        capability_class=CapabilityClass.TOPIC_DISCOVERY,
        expected_route="semantic",
        output_type="list",
    ),
    AcceptanceQuestion(
        id="q28",
        text="Show me files about payment instrument issuers.",
        capability_class=CapabilityClass.TOPIC_DISCOVERY,
        expected_route="semantic",
        output_type="list",
    ),
    AcceptanceQuestion(
        id="q29",
        text="Which NBE documents discuss bank capital requirements?",
        capability_class=CapabilityClass.TOPIC_DISCOVERY,
        expected_route="semantic",
        output_type="list",
    ),
    AcceptanceQuestion(
        id="q30",
        text="Find documents concerning digital lending.",
        capability_class=CapabilityClass.TOPIC_DISCOVERY,
        expected_route="semantic",
        output_type="list",
    ),
    # 7. Document Summaries
    AcceptanceQuestion(
        id="q31",
        text="Summarize the latest directive about foreign exchange.",
        capability_class=CapabilityClass.SUMMARY,
        expected_route="hybrid",
        expected_categories=["Directives", "Domestic Directives"],
        expected_selection="latest",
        output_type="summary",
    ),
    AcceptanceQuestion(
        id="q32",
        text="Give me a short summary of the 2023 annual report.",
        capability_class=CapabilityClass.SUMMARY,
        expected_route="hybrid",
        expected_categories=["Annual Report", "Reports"],
        output_type="summary",
    ),
    AcceptanceQuestion(
        id="q33",
        text="What are the main points in the latest financial stability report?",
        capability_class=CapabilityClass.SUMMARY,
        expected_route="hybrid",
        expected_categories=["Financial Stability Report", "Reports"],
        expected_selection="latest",
        output_type="summary",
    ),
    AcceptanceQuestion(
        id="q34",
        text="Explain this public notice in plain language.",
        capability_class=CapabilityClass.SUMMARY,
        expected_route="hybrid",
        expected_categories=["Public Notice"],
        requires_scope=True,
        output_type="summary",
    ),
    AcceptanceQuestion(
        id="q35",
        text="Summarize the key changes in this regulation.",
        capability_class=CapabilityClass.SUMMARY,
        expected_route="hybrid",
        requires_scope=True,
        output_type="summary",
    ),
    # 8. Targeted Facts And Obligations
    AcceptanceQuestion(
        id="q36",
        text=(
            "What are the minimum capital requirements for "
            "payment instrument issuers?"
        ),
        capability_class=CapabilityClass.TARGETED_FACT,
        expected_route="semantic",
        output_type="fact",
    ),
    AcceptanceQuestion(
        id="q37",
        text="What reporting deadlines does this directive impose?",
        capability_class=CapabilityClass.TARGETED_FACT,
        expected_route="hybrid",
        expected_categories=["Directives", "Domestic Directives"],
        requires_scope=True,
        output_type="fact",
    ),
    AcceptanceQuestion(
        id="q38",
        text="Who is eligible to apply for this license?",
        capability_class=CapabilityClass.TARGETED_FACT,
        expected_route="hybrid",
        requires_scope=True,
        output_type="fact",
    ),
    AcceptanceQuestion(
        id="q39",
        text="What documents must an applicant submit?",
        capability_class=CapabilityClass.TARGETED_FACT,
        expected_route="semantic",
        output_type="fact",
    ),
    AcceptanceQuestion(
        id="q40",
        text="What penalties does the regulation describe?",
        capability_class=CapabilityClass.TARGETED_FACT,
        expected_route="hybrid",
        requires_scope=True,
        output_type="fact",
    ),
    # 9. Comparisons Across Documents
    AcceptanceQuestion(
        id="q41",
        text="Compare the latest two directives about foreign exchange.",
        capability_class=CapabilityClass.COMPARISON,
        expected_route="hybrid",
        expected_categories=["Directives", "Domestic Directives"],
        expected_selection="latest",
        output_type="comparison",
    ),  # top N = 2 technically
    AcceptanceQuestion(
        id="q42",
        text="What changed between the 2022 and 2023 annual reports?",
        capability_class=CapabilityClass.COMPARISON,
        expected_route="hybrid",
        expected_categories=["Annual Report", "Reports"],
        output_type="comparison",
    ),
    AcceptanceQuestion(
        id="q43",
        text="How do the mobile money and payment issuer directives differ?",
        capability_class=CapabilityClass.COMPARISON,
        expected_route="hybrid",
        expected_categories=["Directives", "Domestic Directives"],
        output_type="comparison",
    ),
    AcceptanceQuestion(
        id="q44",
        text="Compare the capital requirements in these two regulations.",
        capability_class=CapabilityClass.COMPARISON,
        expected_route="hybrid",
        requires_scope=True,
        output_type="comparison",
    ),
    AcceptanceQuestion(
        id="q45",
        text="Did the latest public notice change an earlier requirement?",
        capability_class=CapabilityClass.COMPARISON,
        expected_route="hybrid",
        expected_categories=["Public Notice"],
        expected_selection="latest",
        output_type="comparison",
    ),
    # 10. Scoped And Follow-Up Questions
    AcceptanceQuestion(
        id="q46",
        text="Summarize this document.",
        capability_class=CapabilityClass.SCOPED_FOLLOWUP,
        expected_route="hybrid",
        requires_scope=True,
        output_type="summary",
    ),
    AcceptanceQuestion(
        id="q47",
        text="Answer using only this directive.",
        capability_class=CapabilityClass.SCOPED_FOLLOWUP,
        expected_route="hybrid",
        expected_categories=["Directives", "Domestic Directives"],
        requires_scope=True,
        output_type="fact",
    ),
    AcceptanceQuestion(
        id="q48",
        text="Does this document mention reporting obligations?",
        capability_class=CapabilityClass.SCOPED_FOLLOWUP,
        expected_route="hybrid",
        requires_scope=True,
        output_type="fact",
    ),
    AcceptanceQuestion(
        id="q49",
        text="What does it say about minimum capital?",
        capability_class=CapabilityClass.SCOPED_FOLLOWUP,
        expected_route="hybrid",
        requires_scope=True,
        output_type="fact",
    ),
    AcceptanceQuestion(
        id="q50",
        text="Can you explain section 4 in simpler terms?",
        capability_class=CapabilityClass.SCOPED_FOLLOWUP,
        expected_route="hybrid",
        requires_scope=True,
        output_type="fact",
    ),
]
