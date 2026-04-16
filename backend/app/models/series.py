from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class ContentSeries(Base):
    __tablename__ = "content_series"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    preset_type = Column(String(64), nullable=False)
    title = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    owner = relationship("User", back_populates="series")
    series_posts = relationship(
        "SeriesPost", back_populates="series", cascade="all, delete-orphan"
    )


class SeriesPost(Base):
    """Pivot linking a ContentSeries to a Post, preserving step order."""

    __tablename__ = "series_posts"
    __table_args__ = (
        UniqueConstraint("series_id", "post_id", name="uq_series_post"),
        UniqueConstraint("series_id", "step_number", name="uq_series_step"),
    )

    id = Column(Integer, primary_key=True, index=True)
    series_id = Column(Integer, ForeignKey("content_series.id"), nullable=False)
    post_id = Column(Integer, ForeignKey("posts.id"), nullable=False)
    step_number = Column(Integer, nullable=False)

    series = relationship("ContentSeries", back_populates="series_posts")
    post = relationship("Post")
