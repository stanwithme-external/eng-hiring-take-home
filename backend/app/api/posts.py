from typing import Annotated, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user_id
from app.core.database import get_db
from app.models.content_series import ContentSeries
from app.models.post import Post
from app.schemas.post import PostCreate, PostUpdate, PostResponse
from app.schemas.schedule_payload import parse_schedule_payload, compute_post_scheduled_at
from app.services.platform_spacing import assert_platform_schedule_allowed
from app.services.series_posts import recompute_one_post_from_series

router = APIRouter(prefix="/posts", tags=["posts"])

async def _get_owned_series(db: AsyncSession, series_id: int, owner_id: int) -> ContentSeries:
    r = await db.execute(
        select(ContentSeries).where(ContentSeries.id == series_id, ContentSeries.owner_id == owner_id)
    )
    s = r.scalar_one_or_none()
    if not s:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Series not found")
    return s

def _resolve_schedule_for_new_post(
    *,
    scheduled_at: datetime | None,
    series_id: int | None,
    series_position: int | None,
    series: ContentSeries | None,
) -> datetime | None:
    if series_id is None or series is None:
        return scheduled_at
    payload = parse_schedule_payload(dict(series.schedule_payload))
    if payload.pattern == "manual":
        return scheduled_at
    if series_position is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="series_position is required for this series schedule pattern",
        )
    try:
        computed = compute_post_scheduled_at(series.starts_at, payload, series_position)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    return computed

@router.get("", response_model=list[PostResponse])
async def list_posts(
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
    status: Optional[str] = Query(None, description="Filter by status"),
    platform: Optional[str] = Query(None, description="Filter by platform"),
    series_id: Optional[int] = Query(None, description="Filter by content series"),
):
    q = select(Post).where(Post.owner_id == user_id).order_by(
        Post.scheduled_at.desc().nulls_last(),
        Post.created_at.desc()
    )
    if status:
        q = q.where(Post.status == status)
    if platform:
        q = q.where(Post.platform == platform)
    if series_id:
        q = q.where(Post.series_id == series_id)
    result = await db.execute(q)
    return list(result.scalars().all())


@router.post("", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
async def create_post(
    data: PostCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    series = None
    if data.series_id is not None:
        series = await _get_owned_series(db, data.series_id, user_id)

    scheduled_at = _resolve_schedule_for_new_post(
        scheduled_at=data.scheduled_at,
        series_id=data.series_id,
        series_position=data.series_position,
        series=series,
    )

    await assert_platform_schedule_allowed(
        db,
        user_id,
        data.platform,
        scheduled_at,
        self_post_id=None,
        batch_peers=None,
        exclude_ids_from_db=None,
    )
    
    post = Post(
        title=data.title,
        platform=data.platform,
        scheduled_at=scheduled_at,
        status=data.status,
        owner_id=user_id,
        series_id=data.series_id,
        series_position=data.series_position,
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
    if updates.get("series_id") is None and "series_id" in updates:
        updates["series_position"] = None
    if "series_id" in updates and updates["series_id"] is not None:
        await _get_owned_series(db, updates["series_id"], user_id)
    if "series_id" in updates and updates.get("series_id") != post.series_id:
        if "series_position" not in updates:
            updates["series_position"] = None
    
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(post, k, v)
    try:
        await recompute_one_post_from_series(db, post)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            details=str(e)
        ) from e
    await assert_platform_schedule_allowed(
        db,
        user_id,
        post.platform,
        post.scheduled_at,
        self_post_id=post.id,
        batch_peers=None,
        exclude_ids_from_db={post.id},
    )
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
    await db.delete(post)
    await db.commit()
