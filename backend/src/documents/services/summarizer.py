"""
Document summarizer service.

Generates short summaries from extracted markdown text using Groq LLM
with retry logic and content threshold checks.
"""

from __future__ import annotations

import asyncio
import logging

from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

logger = logging.getLogger(__name__)

# Content threshold: skip LLM call for documents with < 200 chars
CONTENT_THRESHOLD = 200
# Kept for backward compatibility with older rows that stored this string as
# their summary; new runs never write it (see generate_summary).
FALLBACK_MESSAGE = "Not enough content to generate summary"
MAX_RETRIES = 5
RETRY_BACKOFF_BASE = 1.0  # seconds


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

    llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0.3)
    chain = prompt | llm

    # Retry loop with exponential backoff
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
            return summary

        except Exception as exc:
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
