from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user_id
from app.core.database import get_db
from app.models.post import Post
from app.models.series import ContentSeries, SeriesPost
from app.schemas.series import (
    PresetInfo,
    PresetStep,
    SeriesConflict,
    SeriesCreate,
    SeriesPostDetail,
    SeriesResponse,
)
from app.services.scheduling import find_conflict, validate_intra_series

router = APIRouter(prefix="/series", tags=["series"])

# ---------------------------------------------------------------------------
# Preset catalog — lives in code, not the DB.
# Each step's offset_days is relative to the series start date.
# ---------------------------------------------------------------------------
PRESETS: dict[str, dict] = {
    "product_launch": {
        "label": "Product Launch",
        "steps": [
            {"step": 0, "title": "Teaser", "offset_days": 0},
            {"step": 1, "title": "Launch Announcement", "offset_days": 1},
            {"step": 2, "title": "Behind the Scenes", "offset_days": 3},
            {"step": 3, "title": "Final Reminder", "offset_days": 7},
        ],
    },
    "weekly_recap": {
        "label": "Weekly Recap",
        "steps": [
            {"step": 0, "title": "Week Kickoff", "offset_days": 0},
            {"step": 1, "title": "Mid-Week Check-In", "offset_days": 3},
            {"step": 2, "title": "Friday Highlights", "offset_days": 5},
            {"step": 3, "title": "Weekend Preview", "offset_days": 6},
        ],
    },
    "event_countdown": {
        "label": "Event Countdown",
        "steps": [
            {"step": 0, "title": "Save the Date", "offset_days": 0},
            {"step": 1, "title": "One Week Out", "offset_days": 7},
            {"step": 2, "title": "Day Before Hype", "offset_days": 13},
            {"step": 3, "title": "It's Happening!", "offset_days": 14},
        ],
    },
    "tutorial_series": {
        "label": "Tutorial Series",
        "steps": [
            {"step": 0, "title": "Introduction", "offset_days": 0},
            {"step": 1, "title": "Part 1: Basics", "offset_days": 2},
            {"step": 2, "title": "Part 2: Deep Dive", "offset_days": 4},
            {"step": 3, "title": "Wrap-Up & Resources", "offset_days": 7},
        ],
    },
}


@router.get("/presets", response_model=list[PresetInfo])
async def list_presets():
    """Return all available series presets. No auth required — purely static data."""
    return [
        PresetInfo(
            key=key,
            label=data["label"],
            steps=[PresetStep(**s) for s in data["steps"]],
        )
        for key, data in PRESETS.items()
    ]


@router.post("", response_model=SeriesResponse, status_code=status.HTTP_201_CREATED)
async def create_series(
    data: SeriesCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    """Create a content series and all its posts atomically.

    Validation order:
    1. Pure in-memory intra-series conflict check (slots against each other).
    2. Per-slot DB conflict check (slots against already-saved posts).

    Returns 422 with structured conflict list if any check fails.
    Returns 201 with the created series on success.
    """
    if data.preset_type not in PRESETS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown preset '{data.preset_type}'. Valid options: {list(PRESETS)}",
        )

    # 1) Intra-series check — catches two slots on same platform within 15 min.
    intra_conflicts = validate_intra_series(data.posts)
    if intra_conflicts:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=[SeriesConflict(**c).model_dump(mode="json") for c in intra_conflicts],
        )

    # 2) DB conflict check — catches conflicts with already-saved posts.
    db_conflicts: list[dict] = []
    for slot in data.posts:
        if slot.scheduled_at:
            conflict_post = await find_conflict(
                db, user_id, slot.platform, slot.scheduled_at
            )
            if conflict_post:
                db_conflicts.append(
                    SeriesConflict(
                        step_number=slot.step_number,
                        platform=slot.platform,
                        scheduled_at=slot.scheduled_at,
                        conflict_title=conflict_post.title,
                        conflict_scheduled_at=conflict_post.scheduled_at,
                    ).model_dump(mode="json")
                )

    if db_conflicts:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=db_conflicts,
        )

    # 3) All clear — create series, posts, and pivot rows in one transaction.
    series = ContentSeries(
        owner_id=user_id,
        preset_type=data.preset_type,
        title=data.title,
    )
    db.add(series)
    await db.flush()  # get series.id without committing

    created_steps: list[SeriesPostDetail] = []
    for slot in sorted(data.posts, key=lambda s: s.step_number):
        post = Post(
            title=slot.title,
            platform=slot.platform,
            scheduled_at=slot.scheduled_at,
            status=slot.status,
            owner_id=user_id,
        )
        db.add(post)
        await db.flush()  # get post.id

        pivot = SeriesPost(
            series_id=series.id,
            post_id=post.id,
            step_number=slot.step_number,
        )
        db.add(pivot)
        await db.flush()

        created_steps.append(SeriesPostDetail(step_number=slot.step_number, post=post))

    await db.commit()
    await db.refresh(series)

    return SeriesResponse(
        id=series.id,
        preset_type=series.preset_type,
        title=series.title,
        created_at=series.created_at,
        posts=created_steps,
    )


@router.get("", response_model=list[SeriesResponse])
async def list_series(
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    """List all series owned by the current user, including their posts."""
    result = await db.execute(
        select(ContentSeries)
        .where(ContentSeries.owner_id == user_id)
        .options(selectinload(ContentSeries.series_posts).selectinload(SeriesPost.post))
        .order_by(ContentSeries.created_at.desc())
    )
    series_list = result.scalars().all()

    return [
        SeriesResponse(
            id=s.id,
            preset_type=s.preset_type,
            title=s.title,
            created_at=s.created_at,
            posts=[
                SeriesPostDetail(step_number=sp.step_number, post=sp.post)
                for sp in sorted(s.series_posts, key=lambda sp: sp.step_number)
            ],
        )
        for s in series_list
    ]
