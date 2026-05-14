"""
Same-platform minimum spacing between scheduled posts (15 minutes).
Authored by Cursor AI
"""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.post import Post

MIN_GAP = timedelta(minutes=15)


async def has_conflict_with_db(
    db: AsyncSession,
    owner_id: int,
    platform: str,
    scheduled_at: datetime,
    *,
    exclude_post_ids: set[int],
) -> bool:
    """True if another post (same owner+platform) has scheduled_at within MIN_GAP of scheduled_at."""
    low = scheduled_at - MIN_GAP
    high = scheduled_at + MIN_GAP
    q = select(Post.id).where(
        Post.owner_id == owner_id,
        Post.platform == platform,
        Post.scheduled_at.isnot(None),
        Post.scheduled_at > low,
        Post.scheduled_at < high,
    )
    if exclude_post_ids:
        q = q.where(Post.id.notin_(exclude_post_ids))
    r = await db.execute(q.limit(1))
    return r.scalar_one_or_none() is not None


def conflicts_with_batch_peers(
    self_post_id: int | None,
    platform: str,
    scheduled_at: datetime,
    peers: list[tuple[int | None, str, datetime]],
) -> bool:
    """Peers are other posts being written in the same operation (same owner)."""
    for peer_id, peer_platform, peer_time in peers:
        if peer_platform != platform:
            continue
        if peer_id is not None and peer_id == self_post_id:
            continue
        delta = peer_time - scheduled_at
        if -MIN_GAP < delta < MIN_GAP:
            return True
    return False


async def assert_platform_schedule_allowed(
    db: AsyncSession,
    owner_id: int,
    platform: str,
    scheduled_at: datetime | None,
    *,
    self_post_id: int | None,
    batch_peers: list[tuple[int | None, str, datetime]] | None = None,
    exclude_ids_from_db: set[int] | None = None,
) -> None:
    if scheduled_at is None:
        return
    ex = set(exclude_ids_from_db or ())
    if self_post_id is not None:
        ex.add(self_post_id)
    if await has_conflict_with_db(db, owner_id, platform, scheduled_at, exclude_post_ids=ex):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Another post on this platform is scheduled within 15 minutes of this time.",
        )
    if batch_peers and conflicts_with_batch_peers(self_post_id, platform, scheduled_at, batch_peers):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Series posts on the same platform must be at least 15 minutes apart.",
        )
