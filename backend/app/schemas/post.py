from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class PostBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    platform: str = Field(..., min_length=1, max_length=64)
    scheduled_at: Optional[datetime] = None
    status: str = "draft"
    series_id: Optional[int] = None
    series_position: Optional[int] = None


class PostCreate(PostBase):
    pass


class PostUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    platform: Optional[str] = Field(default=None, min_length=1, max_length=64)
    scheduled_at: Optional[datetime] = None
    status: Optional[str] = None
    series_id: Optional[int] = None
    series_position: Optional[int] = None


class PostResponse(PostBase):
    id: int
    owner_id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
