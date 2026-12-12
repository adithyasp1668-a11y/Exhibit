"""Time-window helpers shared by the telemetry tools. Everything is UTC."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional


def parse_time(value: object) -> Optional[datetime]:
    """Parse an ISO time (or pass a datetime through) as an aware UTC datetime. None if it is not one."""
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def in_window(when: Optional[datetime], start: str, end: str) -> bool:
    """True if `when` is inside [start, end]. Unparseable bounds do not filter."""
    if when is None:
        return False
    lo, hi = parse_time(start), parse_time(end)
    return (lo is None or when >= lo) and (hi is None or when <= hi)


def clock(when: Optional[datetime]) -> str:
    return when.strftime("%H:%M:%S") if when else "unknown"
