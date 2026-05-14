"""
Validated JSON schedule for ContentSeries.schedule_payload.
Authored by Cursor AI
"""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, TypeAdapter, model_validator

# Same spacing rule as platform_spacing.MIN_GAP (15 minutes between slots).
RELATIVE_MIN_GAP_SECONDS = 15 * 60


class ScheduleManual(BaseModel):
    pattern: Literal["manual"] = "manual"


class ScheduleRelative(BaseModel):
    """
    Series member post times vs series.starts_at.

    Exactly one of:
    - interval_minutes: post at series_position N is starts_at + N * interval (minutes).
    - offsets_seconds: post at position N is starts_at + offsets_seconds[N] (seconds).
    """

    pattern: Literal["relative"] = "relative"
    offsets_seconds: list[int] | None = None
    interval_minutes: int | None = Field(default=None, ge=15)

    @model_validator(mode="after")
    def _relative_xor(self) -> "ScheduleRelative":
        has_interval = self.interval_minutes is not None
        has_offsets = bool(self.offsets_seconds)
        if has_interval and has_offsets:
            raise ValueError(
                "relative schedule: use only one of interval_minutes or offsets_seconds"
            )
        if not has_interval and not has_offsets:
            raise ValueError(
                "relative schedule: set interval_minutes (>= 15) or a non-empty offsets_seconds list"
            )
        if has_offsets and self.offsets_seconds is not None:
            offs = self.offsets_seconds
            for i in range(len(offs) - 1):
                if offs[i + 1] - offs[i] < RELATIVE_MIN_GAP_SECONDS:
                    raise ValueError(
                        "relative offsets_seconds: consecutive positions must be at least "
                        "15 minutes (900 seconds) apart"
                    )
        return self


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
        if payload.interval_minutes is not None:
            return starts_at + timedelta(minutes=int(payload.interval_minutes) * series_position)
        assert payload.offsets_seconds is not None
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
