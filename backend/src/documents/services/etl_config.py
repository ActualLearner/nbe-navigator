from __future__ import annotations

from datetime import datetime
from typing import Any

from django.utils import timezone

from documents.models import ETLConfig


def get_config(key: str) -> Any | None:
    try:
        row = ETLConfig.objects.get(pk=key)
        return row.value
    except ETLConfig.DoesNotExist:
        return None


def set_config(key: str, value: Any) -> None:
    ETLConfig.objects.update_or_create(pk=key, defaults={"value": value})


def get_resume_after() -> datetime | None:
    data = get_config("resume_after")
    if not data:
        return None
    ts = data.get("ts")
    if not ts:
        return None
    # stored as ISO string
    try:
        return datetime.fromisoformat(ts).astimezone(timezone.utc)
    except Exception:
        return None


def set_resume_after(dt: datetime) -> None:
    # store as ISO with timezone info
    iso = dt.astimezone(timezone.utc).isoformat()
    set_config("resume_after", {"ts": iso})
