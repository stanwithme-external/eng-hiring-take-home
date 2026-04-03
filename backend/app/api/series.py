from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user_id
from app.core.database import get_db
from app.models.post import Post
from app.models.series import Series
from app.schemas.series import SeriesCreate, SeriesUpdate, SeriesResponse, SeriesDetailResponse

router = APIRouter(prefix="/series", tags=["series"])


@router.post("", response_model=SeriesDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_series(
    data: SeriesCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    if not data.existing_post_ids:
        raise HTTPException(status_code=422, detail="Series must have at least one post")
    if not data.name or not data.name.strip():
        raise HTTPException(status_code=422, detail="Series name cannot be empty")
    # Check for duplicate name
    existing = await db.execute(
        select(Series).where(Series.owner_id == user_id, Series.name == data.name.strip(), Series.platform == data.platform)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A series with this name already exists on this platform")

    # Validate and fetch existing posts
    result = await db.execute(
        select(Post).where(
            Post.id.in_(data.existing_post_ids),
            Post.owner_id == user_id,
        )
    )
    existing_posts = list(result.scalars().all())
    if len(existing_posts) != len(data.existing_post_ids):
        raise HTTPException(status_code=404, detail="One or more posts not found")
    for p in existing_posts:
        if p.platform != data.platform:
            raise HTTPException(
                status_code=422,
                detail=f"Post '{p.title}' is on {p.platform}, not {data.platform}",
            )
        if p.series_id is not None:
            raise HTTPException(
                status_code=422,
                detail=f"Post '{p.title}' already belongs to a series",
            )
        if p.status != "scheduled":
            raise HTTPException(
                status_code=422,
                detail=f"Post '{p.title}' must have status 'scheduled' to be added to a series",
            )

    # Compute start_date from earliest post
    start_date = min(p.scheduled_at for p in existing_posts)

    # Create series
    series = Series(
        name=data.name,
        platform=data.platform,
        start_date=start_date,
        owner_id=user_id,
    )
    db.add(series)
    await db.flush()

    # Attach posts to series
    for p in existing_posts:
        p.series_id = series.id
    await db.flush()

    # Re-fetch the series with posts to avoid expired attribute issues
    result = await db.execute(
        select(Series)
        .options(selectinload(Series.posts))
        .where(Series.id == series.id)
    )
    series = result.scalar_one()

    return SeriesDetailResponse(
        id=series.id,
        name=series.name,
        platform=series.platform,
        start_date=series.start_date,
        owner_id=series.owner_id,
        created_at=series.created_at,
        post_count=len(series.posts),
        posts=series.posts,
    )


@router.get("", response_model=list[SeriesResponse])
async def list_series(
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
    platform: Optional[str] = Query(None, description="Filter by platform"),
):
    q = (
        select(
            Series,
            func.count(Post.id).label("post_count"),
        )
        .outerjoin(Post, Post.series_id == Series.id)
        .where(Series.owner_id == user_id)
        .group_by(Series.id)
        .order_by(Series.created_at.desc())
    )
    if platform:
        q = q.where(Series.platform == platform)
    result = await db.execute(q)
    rows = result.all()
    return [
        SeriesResponse(
            id=s.id,
            name=s.name,
            platform=s.platform,
            start_date=s.start_date,
            owner_id=s.owner_id,
            created_at=s.created_at,
            post_count=count,
        )
        for s, count in rows
    ]


@router.get("/{series_id}", response_model=SeriesDetailResponse)
async def get_series(
    series_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    result = await db.execute(
        select(Series)
        .options(selectinload(Series.posts))
        .where(Series.id == series_id, Series.owner_id == user_id)
    )
    series = result.scalar_one_or_none()
    if not series:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Series not found")
    return SeriesDetailResponse(
        id=series.id,
        name=series.name,
        platform=series.platform,
        start_date=series.start_date,
        owner_id=series.owner_id,
        created_at=series.created_at,
        post_count=len(series.posts),
        posts=series.posts,
    )


@router.patch("/{series_id}", response_model=SeriesDetailResponse)
async def update_series(
    series_id: int,
    data: SeriesUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    result = await db.execute(
        select(Series)
        .options(selectinload(Series.posts))
        .where(Series.id == series_id, Series.owner_id == user_id)
    )
    series = result.scalar_one_or_none()
    if not series:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Series not found")
    if data.name is not None:
        if not data.name.strip():
            raise HTTPException(status_code=422, detail="Series name cannot be empty")
        # Check for duplicate name
        existing = await db.execute(
            select(Series).where(
                Series.owner_id == user_id, Series.name == data.name.strip(), Series.platform == series.platform, Series.id != series_id
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A series with this name already exists on this platform")
        series.name = data.name.strip()
    await db.commit()
    await db.refresh(series)
    return SeriesDetailResponse(
        id=series.id,
        name=series.name,
        platform=series.platform,
        start_date=series.start_date,
        owner_id=series.owner_id,
        created_at=series.created_at,
        post_count=len(series.posts),
        posts=series.posts,
    )


@router.delete("/{series_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_series(
    series_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    result = await db.execute(
        select(Series).where(Series.id == series_id, Series.owner_id == user_id)
    )
    series = result.scalar_one_or_none()
    if not series:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Series not found")
    # Detach posts so they become standalone
    for post in (await db.execute(select(Post).where(Post.series_id == series_id))).scalars():
        post.series_id = None
    await db.delete(series)
