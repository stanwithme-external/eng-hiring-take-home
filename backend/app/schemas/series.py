from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from app.schemas.post import PostResponse


class SeriesCreate(BaseModel):
    name: str
    platform: str
    existing_post_ids: list[int]


class SeriesUpdate(BaseModel):
    name: Optional[str] = None


class SeriesResponse(BaseModel):
    id: int
    name: str
    platform: str
    start_date: datetime
    owner_id: int
    created_at: Optional[datetime] = None
    post_count: int = 0

    class Config:
        from_attributes = True


class SeriesDetailResponse(SeriesResponse):
    posts: list[PostResponse] = []
