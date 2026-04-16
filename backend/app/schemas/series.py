from datetime import datetime
from typing import Optional

from pydantic import BaseModel, field_validator, model_validator

from app.schemas.post import PostResponse

VALID_PLATFORMS = {"youtube", "instagram", "twitter", "tiktok", "linkedin"}


class SeriesPostSlot(BaseModel):
    """One step in a series create request — maps 1:1 to a Post to be created."""

    step_number: int
    title: str
    platform: str
    scheduled_at: datetime
    status: str = "scheduled"

    @field_validator("platform")
    @classmethod
    def platform_must_be_valid(cls, v: str) -> str:
        if v not in VALID_PLATFORMS:
            raise ValueError(f"platform must be one of {sorted(VALID_PLATFORMS)}")
        return v


class SeriesCreate(BaseModel):
    preset_type: str
    title: str
    posts: list[SeriesPostSlot]

    @model_validator(mode="after")
    def must_have_posts(self) -> "SeriesCreate":
        if not self.posts:
            raise ValueError("A series must have at least one post slot")
        return self


class SeriesConflict(BaseModel):
    """Returned in a 422 body when scheduling conflicts are detected."""

    step_number: int
    platform: str
    scheduled_at: datetime
    conflict_title: str
    conflict_scheduled_at: Optional[datetime] = None


class SeriesPostDetail(BaseModel):
    step_number: int
    post: PostResponse

    class Config:
        from_attributes = True


class SeriesResponse(BaseModel):
    id: int
    preset_type: str
    title: str
    created_at: Optional[datetime] = None
    posts: list[SeriesPostDetail]

    class Config:
        from_attributes = True


class PresetStep(BaseModel):
    step: int
    title: str
    offset_days: int


class PresetInfo(BaseModel):
    key: str
    label: str
    steps: list[PresetStep]
