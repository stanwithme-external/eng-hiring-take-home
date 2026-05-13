from sqlalchemy import Column, DateTime, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base

class ContentSeries(Base):
	__tablename__ = "content_series"

	id = Column(Integer, primary_key=True, index=True)
	title = Column(String(255), nullable=False)
	owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
	starts_at = Column(DateTime(timezone=True), nullable=False)
	schedule_payload = Column(JSON, nullable=False)
	created_at = Column(DateTime(timezone=True), server_default=func.now())
	updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

	owner = relationship("User", back_populates="content_series")
	posts = relationship("Post", back_populates="series")
