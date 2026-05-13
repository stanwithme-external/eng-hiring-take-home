"""
Validated JSON schedule for ContentSeries.schedule_payload.
Authored by Cursor AI
"""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, TypeAdapter


class ScheduleManual(BaseModel):
    pattern: Literal["manual"] = "manual"


class ScheduleRelative(BaseModel):
    pattern: Literal["relative"] = "relative"
    offsets_seconds: list[int] = Field(..., min_length=1)


class ScheduleDaily(BaseModel):
    pattern: Literal["daily"] = "daily"
    time: str = Field(..., description="HH:MM (24h), local to starts_at timezone")


class ScheduleWeekly(BaseModel):
    pattern: Literal["weekly"] = "weekly"
    weekday: int = Field(..., ge=0, le=6, description="0=Monday .. 6=Sunday (datetime.weekday)")
    time: str = Field(..., description="HH:MM (24h)")


SchedulePayload = Annotated[
    Union[ScheduleManual, ScheduleRelative, ScheduleDaily, ScheduleWeekly],
    Field(discriminator="pattern"),
]

_schedule_adapter: TypeAdapter[SchedulePayload] = TypeAdapter(SchedulePayload)


def parse_schedule_payload(data: dict) -> ScheduleManual | ScheduleRelative | ScheduleDaily | ScheduleWeekly:
    return _schedule_adapter.validate_python(data)


def schedule_payload_to_json(model: ScheduleManual | ScheduleRelative | ScheduleDaily | ScheduleWeekly) -> dict:
    return model.model_dump(mode="json")


def _parse_hhmm(s: str) -> time:
    parts = s.strip().split(":")
    if len(parts) != 2:
        raise ValueError("time must be HH:MM")
    h, m = int(parts[0]), int(parts[1])
    return time(h, m)


def compute_post_scheduled_at(
    starts_at: datetime,
    payload: ScheduleManual | ScheduleRelative | ScheduleDaily | ScheduleWeekly,
    series_position: int | None,
) -> datetime | None:
    """
    Materialize scheduled_at for a post in this series.
    Manual pattern: no auto schedule (returns None so caller keeps client-provided time).
    """
    if payload.pattern == "manual":
        return None

    if series_position is None:
        raise ValueError("series_position is required for non-manual schedule patterns")

    if series_position < 0:
        raise ValueError("series_position must be non-negative")

    tz = starts_at.tzinfo or timezone.utc

    if payload.pattern == "relative":
        if series_position >= len(payload.offsets_seconds):
            raise ValueError("series_position out of range for relative offsets")
        sec = payload.offsets_seconds[series_position]
        return starts_at + timedelta(seconds=int(sec))

    if payload.pattern == "daily":
        t = _parse_hhmm(payload.time)
        day = starts_at.date() + timedelta(days=series_position)
        return datetime.combine(day, t, tzinfo=tz)

    if payload.pattern == "weekly":
        t = _parse_hhmm(payload.time)
        target_weekday = payload.weekday
        d = starts_at.date()
        days_ahead = (target_weekday - d.weekday()) % 7
        first = d + timedelta(days=days_ahead)
        slot_date = first + timedelta(weeks=series_position)
        return datetime.combine(slot_date, t, tzinfo=tz)

    raise NotImplementedError
