from datetime import timezone
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user_id
from app.core.database import get_db
from app.models.post import Post
from app.models.series import Series
from app.schemas.post import PostCreate, PostUpdate, PostResponse

router = APIRouter(prefix="/posts", tags=["posts"])

MIN_GAP_MINUTES = 15


def _ensure_utc(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def _check_platform_gap(db, user_id, platform, scheduled_at, exclude_post_id=None):
    """Return conflict detail string if any existing post on same platform is within 15 min."""
    q = select(Post).where(
        Post.owner_id == user_id,
        Post.platform == platform,
        Post.scheduled_at.isnot(None),
    )
    if exclude_post_id:
        q = q.where(Post.id != exclude_post_id)
    result = await db.execute(q)
    for existing in result.scalars():
        diff = abs((_ensure_utc(scheduled_at) - _ensure_utc(existing.scheduled_at)).total_seconds()) / 60
        if diff < MIN_GAP_MINUTES:
            return f"Too close to '{existing.title}' ({diff:.0f} min apart, minimum {MIN_GAP_MINUTES})"
    return None


@router.get("", response_model=list[PostResponse])
async def list_posts(
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
    status: Optional[str] = Query(None, description="Filter by status"),
    platform: Optional[str] = Query(None, description="Filter by platform"),
):
    q = select(Post).where(Post.owner_id == user_id).order_by(Post.scheduled_at.desc().nulls_last(), Post.created_at.desc())
    if status:
        q = q.where(Post.status == status)
    if platform:
        q = q.where(Post.platform == platform)
    result = await db.execute(q)
    return list(result.scalars().all())


@router.post("", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
async def create_post(
    data: PostCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    if data.scheduled_at:
        conflict = await _check_platform_gap(db, user_id, data.platform, data.scheduled_at)
        if conflict:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=conflict)

    post = Post(
        title=data.title,
        platform=data.platform,
        scheduled_at=data.scheduled_at,
        status=data.status,
        owner_id=user_id,
    )
    db.add(post)
    await db.commit()
    await db.refresh(post)
    return post


@router.get("/{post_id}", response_model=PostResponse)
async def get_post(
    post_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    result = await db.execute(select(Post).where(Post.id == post_id, Post.owner_id == user_id))
    post = result.scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    return post


@router.patch("/{post_id}", response_model=PostResponse)
async def update_post(
    post_id: int,
    data: PostUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    result = await db.execute(select(Post).where(Post.id == post_id, Post.owner_id == user_id))
    post = result.scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    updates = data.model_dump(exclude_unset=True)

    # Series post constraints
    if post.series_id:
        if "platform" in updates and updates["platform"] != post.platform:
            raise HTTPException(status_code=422, detail="Cannot change platform of a post in a series")
        if "status" in updates and updates["status"] not in ("scheduled", "published", "failed"):
            raise HTTPException(status_code=422, detail="Series post status can only be: scheduled, published, failed")
        if "scheduled_at" in updates:
            series = (await db.execute(select(Series).where(Series.id == post.series_id))).scalar_one()
            new_time = _ensure_utc(updates["scheduled_at"])
            if new_time < _ensure_utc(series.start_date):
                raise HTTPException(status_code=422, detail="Cannot schedule a post before the series start date")

    # 15-minute platform gap
    new_scheduled = updates.get("scheduled_at", post.scheduled_at)
    new_platform = updates.get("platform", post.platform)
    if new_scheduled:
        conflict = await _check_platform_gap(db, user_id, new_platform, new_scheduled, exclude_post_id=post_id)
        if conflict:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=conflict)

    for k, v in updates.items():
        setattr(post, k, v)
    await db.commit()
    await db.refresh(post)
    return post


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(
    post_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    result = await db.execute(select(Post).where(Post.id == post_id, Post.owner_id == user_id))
    post = result.scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    series_id = post.series_id
    await db.delete(post)
    await db.flush()
    # Auto-delete series if this was the last post
    if series_id:
        remaining = (await db.execute(
            select(func.count(Post.id)).where(Post.series_id == series_id)
        )).scalar()
        if remaining == 0:
            series = (await db.execute(select(Series).where(Series.id == series_id))).scalar_one_or_none()
            if series:
                await db.delete(series)
    await db.commit()
