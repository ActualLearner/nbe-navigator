"""Opens every Google client, so all of them talk to the same API version."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from google.genai import Client
    from google.genai.types import HttpOptions

# google-genai 3 defaults to v1, which lacks the "-latest" models that end our
# fallback chain (core.llm). A chain entry that is not found fails silently: the
# next one answers.
API_VERSION = "v1beta"


def open_client(api_key: str | None, options: HttpOptions | None = None) -> Client:
    # Imported here: the SDK is slow to load, and most commands never use it.
    import google.genai as genai
    from google.genai.types import HttpOptions

    pinned = (options or HttpOptions()).model_copy(update={"api_version": API_VERSION})
    return genai.Client(api_key=api_key, http_options=pinned)
