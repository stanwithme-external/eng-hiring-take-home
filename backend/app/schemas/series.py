from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel

from app.schemas.post import PostResponse


class SeriesCreate(BaseModel):
    name: str
    platform: str
    on_failure: Literal["continue", "pause"] = "continue"
    existing_post_ids: list[int]


class SeriesResponse(BaseModel):
    id: int
    name: str
    platform: str
    start_date: datetime
    on_failure: Literal["continue", "pause"] = "continue"
    owner_id: int
    created_at: Optional[datetime] = None
    post_count: int = 0

    class Config:
        from_attributes = True


class SeriesDetailResponse(SeriesResponse):
    posts: list[PostResponse] = []
