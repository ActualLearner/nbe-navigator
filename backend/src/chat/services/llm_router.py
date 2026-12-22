"""D21 LLM router — one structured-output call that classifies a question.

The router is a *classifier*, never an answerer: it receives the question and
the active sources' declared category vocabulary and returns a JSON plan that
is validated and mapped onto the exact ``QueryPlan`` shape the regex planner
(``question_signals``) produces. Everything downstream — structured retrieval,
semantic retrieval, composition — stays deterministic (decisions.md #9).

Failure semantics (D22): any failure of this module raises the typed
:class:`RouterError`; the caller (``build_plan``) falls back to the regex
planner and logs the reason.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date

from django.conf import settings

from .question_signals import (
    _CONVERSATIONAL_REFERENT_RE,
    _SCOPE_RE,
    DateWindow,
    Intent,
    QueryPlan,
    active_category_vocab,
    detect_categories,
    question_subject,
)

logger = logging.getLogger("chat.router")

ROUTER_TIMEOUT_SECONDS = 3
ROUTER_MAX_TOKENS = 512
MAX_DATE_WINDOWS = 6

_ALLOWED_INTENTS = (
    "count",
    "availability",
    "list",
    "fact",
    "summary",
    "comparison",
)
_ALLOWED_TEMPORAL = ("latest", "earliest")
# Unknown keys are rejected outright — a silent schema drift must not be
# interpreted as a valid plan.
_ALLOWED_KEYS = {
    "intents",
    "temporal_selection",
    "categories",
    "date_windows",
    "is_content_question",
    "subject",
}

_SYSTEM_PROMPT = """\
You are the query router for a document-search system covering National Bank \
of Ethiopia (NBE) regulatory documents. Classify the user's question into a \
JSON plan. Today's date is {today}. The active document categories are: \
{categories}.

Return ONLY a JSON object with exactly these keys:
- "intents": array of one or more values from ["count", "availability", \
"list", "fact", "summary", "comparison"]. Include EVERY intent the question \
expresses ("how many X are there and list them" -> ["count", "list"]).
- "temporal_selection": null, or "latest" / "earliest" when the question asks \
for the newest/oldest matching document.
- "categories": array of zero or more category names copied EXACTLY from the \
active categories list above. Never invent a category name.
- "date_windows": array of the date ranges the question targets. Each window \
is {{"label": string, "start_year": int, "start_month": int (1-12), \
"end_year": int, "end_month": int (1-12)}}. A question like "documents from \
February or April 2026" has TWO windows. Resolve relative phrases ("last \
month", "this quarter") against today's date. A bare year means January \
through December.
- "is_content_question": true when the question asks about what documents \
say (requirements, rules, explanations), false when it is purely structural \
(counts, availability, lists).
- "subject": the words of the question that say what the wanted documents are \
about or called, copied exactly ("how many directives about capital adequacy" \
-> "capital adequacy"; "do you have SBB/90/2024" -> "SBB/90/2024"; "the latest \
forex directive" -> "forex"). null when the question only names a document \
type or a date.

Disambiguation rules:
- Use intent "list" whenever the question asks WHICH document(s) match — \
including superlative phrasing like "the most recent annual report", \
"the earliest proclamation", or "what directives exist".
- Use intent "comparison" only when the question compares TWO items or \
asks whether something changed versus an EARLIER/PREVIOUS version ("did X \
change an earlier requirement?"). A plain request to summarize one \
document's content — even its changes ("summarize the key changes in this \
regulation") — stays intent "summary".
- Reserve intent "summary" for requests to restate a whole document more \
simply ("in plain language", "main points"). Explaining ONE section or \
point ("section 4 in simpler terms") is intent "fact".
- Questions about what a rule REQUIRES in substance ("what documents must \
an applicant submit?", "what are the penalties?") are intent "fact", not \
"list" — they ask for requirements, not a document inventory.

Output valid JSON only."""


class RouterError(Exception):
    """Typed failure of the router call or its output validation (D22)."""


def _get_client():
    """Build the router's fallback client. Module-level seam so tests can patch it."""
    from core.llm import build_llm

    return build_llm(
        settings.LLM_ROUTER_CHAIN,
        temperature=0,
        max_tokens=ROUTER_MAX_TOKENS,
        reasoning_effort="low",
        timeout=ROUTER_TIMEOUT_SECONDS,
        model_kwargs={"response_format": {"type": "json_object"}},
    )


def _build_prompt(question: str) -> str:
    today = date.today()
    names = sorted({entry["name"] for entry in active_category_vocab()})
    return (
        _SYSTEM_PROMPT.format(
            today=today.isoformat(),
            categories=", ".join(names) if names else "(none)",
        )
        + "\n\nQuestion: "
        + question
    )


def llm_build_plan(
    question: str,
    *,
    explicit_document_ids: tuple[int, ...] = (),
) -> QueryPlan:
    """Classify a question via one structured-output call.

    Raises ``RouterError`` on any failure — timeout, provider error, invalid
    JSON, unknown fields, or schema violations — never a partial plan.
    """
    text = question or ""
    client = _get_client()
    try:
        response = client.invoke(_build_prompt(text))
    except Exception as exc:
        raise RouterError(f"router call failed: {exc}") from exc

    content = (
        response
        if isinstance(response, str)
        else getattr(response, "content", str(response))
    )
    if isinstance(content, list):  # some providers return content blocks
        content = "".join(
            part.get("text", "") if isinstance(part, dict) else str(part)
            for part in content
        )
    payload = _parse_json(content)
    return _plan_from_payload(
        payload, question=text, explicit_document_ids=explicit_document_ids
    )


# ── Validation ────────────────────────────────────────────────────────────────


def _parse_json(content: str) -> dict:
    try:
        payload = json.loads(content)
    except (TypeError, ValueError) as exc:
        raise RouterError(f"router returned invalid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise RouterError("router returned non-object JSON")
    return payload


def _require_str_list(payload: dict, key: str) -> list[str]:
    value = payload.get(key, [])
    if not isinstance(value, list) or any(not isinstance(v, str) for v in value):
        raise RouterError(f"router field {key!r} must be a list of strings")
    return value


def _validated_categories(raw: list[str]) -> tuple[str, ...]:
    vocab = {entry["name"] for entry in active_category_vocab()}
    out: list[str] = []
    for name in raw:
        if name not in vocab:
            raise RouterError(f"router returned unknown category {name!r}")
        if name not in out:
            out.append(name)
    return tuple(out)


def _validated_windows(raw: list[dict]) -> tuple[DateWindow, ...]:
    if len(raw) > MAX_DATE_WINDOWS:
        raise RouterError(f"router returned more than {MAX_DATE_WINDOWS} windows")
    windows: list[DateWindow] = []
    for item in raw:
        if not isinstance(item, dict):
            raise RouterError("each date window must be an object")
        allowed = {"label", "start_year", "start_month", "end_year", "end_month"}
        if set(item) != allowed:
            raise RouterError(f"date window has unexpected fields: {sorted(item)}")
        label = item["label"]
        if not isinstance(label, str) or not label.strip():
            raise RouterError("date window label must be a non-empty string")
        numbers = {}
        for key in ("start_year", "start_month", "end_year", "end_month"):
            value = item[key]
            if isinstance(value, bool) or not isinstance(value, int):
                raise RouterError(f"date window field {key!r} must be an integer")
            numbers[key] = value
        for key in ("start_month", "end_month"):
            if not 1 <= numbers[key] <= 12:
                raise RouterError(f"date window {key} out of range")
        for key in ("start_year", "end_year"):
            if not 1970 <= numbers[key] <= 2100:
                raise RouterError(f"date window {key} out of range")
        windows.append(
            DateWindow(
                label=label,
                start_year=numbers["start_year"],
                start_month=numbers["start_month"],
                end_year=numbers["end_year"],
                end_month=numbers["end_month"],
            )
        )
    return tuple(windows)


def _validated_subject(
    payload: dict, question: str, categories: tuple[str, ...]
) -> str | None:
    """The router's subject if the question contains it, else the planner's own."""
    raw = payload.get("subject")
    if "subject" in payload and raw is None:
        return None
    if isinstance(raw, str) and raw.strip():
        subject = " ".join(raw.casefold().split())
        if subject in " ".join(question.casefold().split()):
            # "newest directives" only repeats the type and the order.
            named = re.search(r"\d", subject) or question_subject(subject, categories)
            return subject if named else None
    return question_subject(question, categories)


def _primary_intent(intents: list[str]) -> Intent:
    # Precedence mirrors the regex planner so both adapters rank identically.
    ranked: tuple[Intent, ...] = (
        "comparison",
        "summary",
        "count",
        "availability",
        "list",
    )
    for candidate in ranked:
        if candidate in intents:
            return candidate
    return "fact"


def _plan_from_payload(
    payload: dict,
    *,
    question: str,
    explicit_document_ids: tuple[int, ...] = (),
) -> QueryPlan:
    unknown_keys = set(payload) - _ALLOWED_KEYS
    if unknown_keys:
        raise RouterError(f"router returned unknown fields: {sorted(unknown_keys)}")

    raw_intents = _require_str_list(payload, "intents")
    intents: list[str] = []
    for raw in raw_intents:
        if raw not in _ALLOWED_INTENTS:
            raise RouterError(f"router returned unknown intent {raw!r}")
        if raw not in intents:
            intents.append(raw)
    if not intents:
        raise RouterError("router returned no intent")

    temporal = payload.get("temporal_selection")
    if temporal is not None and temporal not in _ALLOWED_TEMPORAL:
        raise RouterError(f"unknown temporal_selection {temporal!r}")

    categories = _validated_categories(_require_str_list(payload, "categories"))
    raw_windows = payload.get("date_windows", [])
    if not isinstance(raw_windows, list):
        raise RouterError("router field 'date_windows' must be a list")
    windows = _validated_windows(raw_windows)

    is_content = payload.get("is_content_question", True)
    if not isinstance(is_content, bool):
        raise RouterError("router field 'is_content_question' must be a boolean")

    wants_count = "count" in intents
    wants_availability = "availability" in intents
    wants_list = "list" in intents
    intent = _primary_intent(intents)
    named = detect_categories(question)
    if intent == "fact":
        # A guessed type hides the answer: "What is the reserve requirement?"
        # searched only regulations, but a directive sets it. Lists and counts
        # keep the guess, which maps words like "laws" to a type.
        categories = tuple(name for name in categories if name in named)
    elif not is_content:
        # Without the type it names, "How many directives are in the collection?"
        # counts every document.
        categories = categories or named

    return QueryPlan(
        intent=intent,
        temporal_selection=temporal,
        categories=categories,
        date_windows=windows,
        topic_text=question if is_content else None,
        subject=(
            _validated_subject(payload, question, categories)
            if wants_count or wants_availability or wants_list or temporal
            else None
        ),
        explicit_document_ids=tuple(explicit_document_ids),
        conversation_scope=(
            bool(explicit_document_ids)
            or bool(_SCOPE_RE.search(question))
            or bool(_CONVERSATIONAL_REFERENT_RE.search(question))
        ),
        wants_count=wants_count,
        wants_availability=wants_availability,
        wants_list=wants_list,
        is_content_question=is_content,
    )
