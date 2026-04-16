from datetime import datetime
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user_id
from app.core.database import get_db
from app.models.post import Post
from app.models.series import SeriesPost, ContentSeries
from app.schemas.post import PostCreate, PostUpdate, PostResponse, PostSeriesMembership
from app.services.scheduling import find_conflict

router = APIRouter(prefix="/posts", tags=["posts"])


@router.get("", response_model=list[PostResponse])
async def list_posts(
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
    status: Optional[str] = Query(None, description="Filter by status"),
    platform: Optional[str] = Query(None, description="Filter by platform"),
    from_time: Optional[datetime] = Query(None, description="Filter scheduled_at >= from_time"),
    to_time: Optional[datetime] = Query(None, description="Filter scheduled_at <= to_time"),
):
    q = (
        select(Post)
        .where(Post.owner_id == user_id)
        .order_by(Post.scheduled_at.desc().nulls_last(), Post.created_at.desc())
    )
    if status:
        q = q.where(Post.status == status)
    if platform:
        q = q.where(Post.platform == platform)
    if from_time:
        q = q.where(Post.scheduled_at >= from_time)
    if to_time:
        q = q.where(Post.scheduled_at <= to_time)
    posts = list((await db.execute(q)).scalars().all())

    # Fetch series membership for all returned posts in one query
    post_ids = [p.id for p in posts]
    membership_map: dict[int, PostSeriesMembership] = {}
    if post_ids:
        pivot_q = (
            select(SeriesPost, ContentSeries.title)
            .join(ContentSeries, SeriesPost.series_id == ContentSeries.id)
            .where(SeriesPost.post_id.in_(post_ids))
        )
        for pivot, series_title in (await db.execute(pivot_q)).all():
            membership_map[pivot.post_id] = PostSeriesMembership(
                series_id=pivot.series_id,
                series_title=series_title,
                step_number=pivot.step_number,
            )

    # Build responses with series field populated where applicable
    responses = []
    for post in posts:
        r = PostResponse.model_validate(post)
        r.series = membership_map.get(post.id)
        responses.append(r)
    return responses


@router.post("", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
async def create_post(
    data: PostCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    if data.scheduled_at:
        conflict = await find_conflict(db, user_id, data.platform, data.scheduled_at)
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"'{conflict.title}' is already scheduled on {data.platform} "
                    f"within 15 minutes of {data.scheduled_at.isoformat()}"
                ),
            )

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

    # Determine the effective platform and scheduled_at after this update
    effective_platform = data.platform if data.platform is not None else post.platform
    effective_scheduled_at = data.scheduled_at if data.scheduled_at is not None else post.scheduled_at

    if effective_scheduled_at:
        conflict = await find_conflict(
            db, user_id, effective_platform, effective_scheduled_at, exclude_post_id=post_id
        )
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"'{conflict.title}' is already scheduled on {effective_platform} "
                    f"within 15 minutes of {effective_scheduled_at.isoformat()}"
                ),
            )

    for k, v in data.model_dump(exclude_unset=True).items():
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
    await db.delete(post)
    await db.commit()
