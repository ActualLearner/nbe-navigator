"""Shared fixtures/helpers for the chat test suite."""

from datetime import date

from asgiref.sync import async_to_sync

# A fixed "today" keeps relative date phrases deterministic in tests.
TODAY = date(2026, 6, 23)


def drain(async_gen):
    """Collect an async generator into a list synchronously for tests."""

    async def _collect():
        return [item async for item in async_gen]

    return async_to_sync(_collect)()
