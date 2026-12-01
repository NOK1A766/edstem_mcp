from datetime import UTC, datetime, timedelta


def in_rolling_window(created_at: str, *, now: datetime, days: int) -> bool:
    created = datetime.fromisoformat(created_at)
    if created.utcoffset() is None:
        raise ValueError("Thread creation time must include a timezone.")
    end = now.astimezone(UTC)
    return end - timedelta(days=days) <= created <= end
