from __future__ import annotations

from datetime import datetime, timedelta, timezone


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def round_up_to_step(dt: datetime, minutes_step: int) -> datetime:
    if dt.tzinfo is None:
        raise ValueError("dt must be timezone-aware")
    discard = timedelta(minutes=dt.minute % minutes_step, seconds=dt.second, microseconds=dt.microsecond)
    if discard == timedelta(0):
        return dt.replace(second=0, microsecond=0)
    return (dt + (timedelta(minutes=minutes_step) - discard)).replace(second=0, microsecond=0)


def generate_slots_next_24h(step_minutes: int) -> list[datetime]:
    start = round_up_to_step(utc_now(), step_minutes)
    end = utc_now() + timedelta(hours=24)
    slots: list[datetime] = []
    cur = start
    while cur <= end:
        slots.append(cur)
        cur = cur + timedelta(minutes=step_minutes)
    return slots
