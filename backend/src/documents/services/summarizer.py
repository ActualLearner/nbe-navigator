"""
Document summarizer service.

Generates short summaries from extracted markdown text using Groq LLM
with retry logic and content threshold checks.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import re

from django.conf import settings

from core.llm import (
    LLMUnavailableError,
    ProviderAuthError,
    build_llm,
    is_auth_error,
)
from core.prompts import PromptTemplate
from documents.services.language_filter import readable_text
from documents.services.token_utils import estimate_prompt_tokens

logger = logging.getLogger(__name__)

# Readable characters a document needs for a summary. Below this it is a letterhead or
# scattered words, and models then make something up from the title.
CONTENT_THRESHOLD = 600
# What the model answers when the text says nothing about the document.
NO_SUMMARY = "NONE"
# Kept for backward compatibility with older rows that stored this string as
# their summary; new runs never write it (see generate_summary).
MAX_RETRIES = 2

_LEAKED_PREFIX_RE = re.compile(
    r"^here is (?:an? )?\d+(?:\s*[-–]\s*\d+)?\s*-?\s*"
    r"sentence summary of the document:\s*",
    re.IGNORECASE,
)


def _strip_leaked_prefix(summary: str) -> str:
    return _LEAKED_PREFIX_RE.sub("", summary, count=1).strip()


RETRY_BACKOFF_BASE = 1.0  # seconds

MAX_INPUT_TOKENS = 4000
MIN_INPUT_TOKENS = 1000
SUMMARY_TEMPERATURE = 0.3
SUMMARY_MAX_TOKENS = 1024
HEAD_RATIO = 0.75
ELISION_MARKER = "\n\n[... middle of document omitted for length ...]\n\n"


def fit_to_token_budget(markdown: str, max_tokens: int = MAX_INPUT_TOKENS) -> str:
    """Trim oversized markdown to max_tokens, keeping the head and tail.

    Groq's free tier refuses any request over 8,000 tokens (input plus
    SUMMARY_MAX_TOKENS), so the budget is counted with the upper-bound
    estimate: a 4-characters-a-token cut sent Amharic documents over it.
    """
    tokens = estimate_prompt_tokens(markdown)
    if tokens <= max_tokens:
        return markdown
    keep = len(markdown) * max_tokens // tokens
    while True:
        head_chars = int(keep * HEAD_RATIO)
        tail_chars = keep - head_chars
        trimmed = (
            markdown[:head_chars]
            + ELISION_MARKER
            + markdown[len(markdown) - tail_chars :]
        )
        # Ethiopic text is denser at one end than the other; shrink until it fits.
        if estimate_prompt_tokens(trimmed) <= max_tokens or keep == 0:
            return trimmed
        keep = keep * 9 // 10


def _get_summarizer_client():
    # Gemini first: Groq's requests of the day are for the chat, which starts there.
    chain = sorted(settings.LLM_CHAIN.split(","), key=lambda e: "gemini:" not in e)
    return build_llm(
        chain,
        temperature=SUMMARY_TEMPERATURE,
        max_tokens=SUMMARY_MAX_TOKENS,
        reasoning_effort="low",
    )


# Backward-compatibility alias for tests that patch ChatGroq on this module
ChatGroq = _get_summarizer_client


async def generate_summary(markdown: str) -> str | None:
    """
    Generate a short summary from extracted markdown text.

    Args:
        markdown: Extracted markdown text from a document

    Returns:
        The summary, "" when the text does not say enough for one, or None when
        generation failed and should be tried again.
    """
    title = markdown.partition("\n")[0]
    readable = readable_text(markdown)
    if len(readable) < CONTENT_THRESHOLD:
        return ""

    markdown = fit_to_token_budget(f"{title}\n\n{readable}")

    prompt_template = PromptTemplate.from_messages(
        [
            (
                "system",
                "You are a concise document summarizer for a library of official "
                "Ethiopian documents. Generate a short 1-2 sentence summary of the "
                "document. Be specific and informative: name the institution and the "
                "main rules, figures or topics. Write in English, also when the "
                "document is in Amharic. Take facts only from the text, and never "
                "comment on its layout or quality. Only if the text gives no idea of "
                "the subject, because it is unreadable, a letterhead or an advert, "
                f"answer just {NO_SUMMARY}.",
            ),
            (
                "user",
                "Summarize this document:\n\n{text}",
            ),
        ]
    )

    client = ChatGroq() if callable(ChatGroq) else ChatGroq

    try:
        budget = MAX_INPUT_TOKENS
        for attempt in range(MAX_RETRIES):
            try:
                formatted_messages = prompt_template.format_messages(text=markdown)
                if hasattr(client, "ainvoke"):
                    result = await client.ainvoke(formatted_messages)
                elif hasattr(client, "invoke"):
                    result = await asyncio.to_thread(client.invoke, formatted_messages)
                else:
                    result = str(client)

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

                if summary.strip(' ."*') == NO_SUMMARY:
                    return ""

                logger.debug("Generated summary: %s", summary[:50])
                return _strip_leaked_prefix(summary)

            except LLMUnavailableError:
                # Every provider is rate limited, down or rejecting its key: the
                # next document would fail the same way, so stop the pass.
                raise
            except Exception as exc:
                if is_auth_error(exc):
                    raise ProviderAuthError(str(exc)) from exc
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
                    # The document stays queued for the next pass; the pass's run
                    # record counts it. One error per document per hour was noise.
                    logger.warning("Summary generation exhausted retries")
                    return None

        return None
    finally:
        aclose = getattr(client, "aclose", None)
        if aclose is not None:
            # Unconfigured test mocks expose an aclose attribute that is not
            # awaitable; real clients return a coroutine.
            result = aclose()
            if inspect.isawaitable(result):
                await result
