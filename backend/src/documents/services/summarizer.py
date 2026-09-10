"""
Document summarizer service.

Generates short summaries from extracted markdown text using Groq LLM
with retry logic and content threshold checks.
"""

from __future__ import annotations

import asyncio
import logging
import re

from documents.services.token_utils import estimate_tokens
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

logger = logging.getLogger(__name__)

# Content threshold: skip LLM call for documents with < 200 chars
CONTENT_THRESHOLD = 200
# Kept for backward compatibility with older rows that stored this string as
# their summary; new runs never write it (see generate_summary).
MAX_RETRIES = 2

# The system prompt asks for "a short 1-2 sentence summary of the document";
# the model sometimes echoes that instruction as a prefix ("Here is a 2-sentence
# summary of the document: ..."). Strip it deterministically rather than
# trusting prompt wording alone.
_LEAKED_PREFIX_RE = re.compile(
    r"^here is (?:an? )?\d+(?:\s*[-–]\s*\d+)?\s*-?\s*"  # noqa: E501 — keep pattern whole
    r"sentence summary of the document:\s*",
    re.IGNORECASE,
)


def _strip_leaked_prefix(summary: str) -> str:
    return _LEAKED_PREFIX_RE.sub("", summary, count=1).strip()


RETRY_BACKOFF_BASE = 1.0  # seconds

# Groq's free-tier per-minute token limit for llama-3.3-70b-versatile is far
# below the model context window, so a 148-page proclamation (~70k tokens)
# can never be sent whole — it exhausted all retries every night. For a 1–2
# sentence summary, head+tail beats map-reduce: NBE documents carry the
# title/purpose on the cover and the effective date/signature at the end,
# and it stays a single LLM call.
MAX_INPUT_TOKENS = 4000
MIN_INPUT_TOKENS = 1000
# Summary-generation knobs: shaped for Groq free-tier TPM (input + completion
# must stay under 8,000 together) — see the input-shrinking constants above.
SUMMARY_TEMPERATURE = 0.3
SUMMARY_MAX_TOKENS = 1024
HEAD_RATIO = 0.75
ELISION_MARKER = "\n\n[... middle of document omitted for length ...]\n\n"


def fit_to_token_budget(markdown: str, max_tokens: int = MAX_INPUT_TOKENS) -> str:
    """Trim oversized markdown to ~max_tokens, keeping the head and tail."""
    if estimate_tokens(markdown) <= max_tokens:
        return markdown
    budget_chars = max_tokens * 4  # mirrors estimate_tokens' 4 chars/token
    head_chars = int(budget_chars * HEAD_RATIO)
    tail_chars = budget_chars - head_chars
    return markdown[:head_chars] + ELISION_MARKER + markdown[-tail_chars:]


async def generate_summary(markdown: str) -> str | None:
    """
    Generate a short summary from extracted markdown text.

    Args:
        markdown: Extracted markdown text from a document

    Returns:
        Summary string, or None if generation failed or content too short.
        Never returns an empty string.
    """
    # Content threshold check
    if len(markdown.strip()) < CONTENT_THRESHOLD:
        logger.debug("Markdown too short (%d chars), skipping", len(markdown))
        return None

    markdown = fit_to_token_budget(markdown)

    # Build the prompt
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are a concise document summarizer. Generate a short 1-2 sentence "
                "summary of the document. Be specific and informative.",
            ),
            (
                "user",
                "Summarize this document:\n\n{text}",
            ),
        ]
    )

    from django.conf import settings

    # Cap completion tokens: reasoning models burn their default budget
    # before writing anything, and Groq free-tier TPM counts the whole
    # request (input + completion) — must stay under 8,000 together.
    llm = ChatGroq(
        model=settings.GROQ_MODEL,
        temperature=SUMMARY_TEMPERATURE,
        max_tokens=SUMMARY_MAX_TOKENS,
        # gpt-oss reasons before answering; unbounded reasoning burns the
        # completion budget on nothing.
        reasoning_effort="low",
    )
    chain = prompt | llm

    # Retry loop with exponential backoff. A 413 (payload over the free
    # tier's token ceiling) halves the input instead of consuming an
    # attempt — the estimate can undershoot real tokenization on
    # number-heavy financial text.
    budget = MAX_INPUT_TOKENS
    for attempt in range(MAX_RETRIES):
        try:
            result = await asyncio.to_thread(chain.invoke, {"text": markdown})
            summary = (
                result.content.strip()
                if hasattr(result, "content")
                else str(result).strip()
            )

            # Empty string prevention
            if not summary:
                logger.warning(
                    "LLM returned empty summary, attempt %d/%d",
                    attempt + 1,
                    MAX_RETRIES,
                )
                if attempt < MAX_RETRIES - 1:
                    backoff = RETRY_BACKOFF_BASE * (2**attempt)
                    await asyncio.sleep(backoff)
                    continue
                return None

            logger.debug("Generated summary: %s", summary[:50])
            return _strip_leaked_prefix(summary)

        except Exception as exc:
            if "413" in str(exc) or "Payload Too Large" in str(exc):
                budget = max(budget // 2, MIN_INPUT_TOKENS)
                markdown = fit_to_token_budget(markdown, budget)
                logger.warning(
                    "Payload over token ceiling — retrying with %d-token input",
                    budget,
                )
                continue
            logger.warning(
                "Summary generation failed on attempt %d/%d: %s",
                attempt + 1,
                MAX_RETRIES,
                exc,
            )
            if attempt < MAX_RETRIES - 1:
                backoff = RETRY_BACKOFF_BASE * (2**attempt)
                await asyncio.sleep(backoff)
            else:
                logger.error(
                    "Summary generation exhausted retries for markdown: %s",
                    markdown[:100],
                )
                return None

    return None
