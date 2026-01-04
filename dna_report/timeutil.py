from __future__ import annotations

from datetime import datetime, timezone


def now_timestamp(local: bool = True) -> str:
    """Return a filename-safe timestamp like YYYYMMDD_HHMMSS."""
    dt = datetime.now().astimezone() if local else datetime.now(timezone.utc)
    return dt.strftime("%Y%m%d_%H%M%S")


def now_iso(local: bool = True) -> str:
    """Return an ISO timestamp with timezone info (seconds precision)."""
    dt = datetime.now().astimezone() if local else datetime.now(timezone.utc)
    return dt.isoformat(timespec="seconds")

