from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.post import Post

SPACING_MINUTES = 15


async def find_conflict(
    db: AsyncSession,
    owner_id: int,
    platform: str,
    scheduled_at,
    exclude_post_id: int | None = None,
) -> Post | None:
    """Return a conflicting Post if any post on the same platform by the same user
    is scheduled within SPACING_MINUTES of `scheduled_at`, else None."""
    window_start = scheduled_at - timedelta(minutes=SPACING_MINUTES)
    window_end = scheduled_at + timedelta(minutes=SPACING_MINUTES)
    q = select(Post).where(
        Post.owner_id == owner_id,
        Post.platform == platform,
        Post.scheduled_at > window_start,
        Post.scheduled_at < window_end,
    )
    if exclude_post_id is not None:
        q = q.where(Post.id != exclude_post_id)
    result = await db.execute(q)
    return result.scalar_one_or_none()


def validate_intra_series(slots: list) -> list[dict]:
    """Pure in-memory check: return conflict details for any two slots on the same
    platform that are within SPACING_MINUTES of each other.

    Must be called BEFORE any DB inserts so we catch conflicts between slots that
    don't yet exist in the database.
    """
    conflicts: list[dict] = []
    by_platform: dict[str, list] = {}
    for slot in slots:
        if slot.scheduled_at:
            by_platform.setdefault(slot.platform, []).append(slot)

    for platform, group in by_platform.items():
        group_sorted = sorted(group, key=lambda s: s.scheduled_at)
        for i in range(len(group_sorted) - 1):
            a = group_sorted[i]
            b = group_sorted[i + 1]
            gap_seconds = (b.scheduled_at - a.scheduled_at).total_seconds()
            if gap_seconds < SPACING_MINUTES * 60:
                conflicts.append(
                    {
                        "step_number": b.step_number,
                        "platform": platform,
                        "scheduled_at": b.scheduled_at.isoformat(),
                        "conflict_title": a.title,
                        "conflict_scheduled_at": a.scheduled_at.isoformat(),
                    }
                )

    return conflicts
