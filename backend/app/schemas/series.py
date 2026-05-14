from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

class SeriesBase(BaseModel):
	title: str
	starts_at: datetime
	schedule_payload: dict[str, Any] = Field(
		...,
		description="",
	)

class SeriesCreate(SeriesBase):
	pass

class SeriesUpdate(BaseModel):
	title: Optional[str] = None
	starts_at: Optional[datetime] = None
	schedule_payload: Optional[dict[str, Any]] = None

class SeriesResponse(SeriesBase):
	id: int
	owner_id: int
	created_at: Optional[datetime] = None
	updated_at: Optional[datetime] = None

	class Config:
		from_attributes = True
