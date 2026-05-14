from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated

from app.api.deps import get_current_user_id
from app.core.database import get_db
from app.models.content_series import ContentSeries
from app.models.post import Post
from app.schemas.schedule_payload import parse_schedule_payload, schedule_payload_to_json
from app.schemas.series import SeriesResponse, SeriesCreate, SeriesUpdate

router = APIRouter(prefix="/series", tags=["series"])

def _validate_schedule_payload(payload: dict) -> dict:
	try:
		model = parse_schedule_payload(payload)
	except ValidationError as e:
		raise HTTPException(
			status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
			detail=e.errors()
		) from e
	return schedule_payload_to_json(model)

@router.get("", response_model=list[SeriesResponse])
async def list_series(
	db: Annotated[AsyncSession, Depends(get_db)],
	user_id: Annotated[int, Depends(get_current_user_id)],
):
	r = await db.execute(
		select(ContentSeries)
		.where(ContentSeries.owner_id == user_id)
		.order_by(ContentSeries.starts_at.desc())
	)
	return list(r.scalars().all())

@router.post("", response_model=SeriesResponse, status_code=status.HTTP_201_CREATED)
async def create_series(
	data: SeriesCreate,
	db: Annotated[AsyncSession, Depends(get_db)],
	user_id: Annotated[int, Depends(get_current_user_id)],
):
	payload_json = _validate_schedule_payload(data.schedule_payload)
	series = ContentSeries(
		title=data.title,
		owner_id=user_id,
		starts_at=data.starts_at,
		schedule_payload=payload_json,
	)
	db.add(series)
	await db.commit()
	await db.refresh(series)
	return series

@router.get("/{series_id}", response_model=SeriesResponse)
async def get_series(
	series_id: int,
	db: Annotated[AsyncSession, Depends(get_db)],
	user_id: Annotated[int, Depends(get_current_user_id)],
):
	r = await db.execute(
		select(ContentSeries)
		.where(
			ContentSeries.id == series_id,
			ContentSeries.owner_id == user_id,
		)
	)
	series = r.scalar_one_or_none()
	if not series:
		raise HTTPException(
			status_code=status.HTTP_404_NOT_FOUND,
			detail="Series not found"
		)
	return series

@router.patch("/{series_id}", response_model=SeriesResponse)
async def update_series(
	series_id: int,
	data: SeriesUpdate,
	db: Annotated[AsyncSession, Depends(get_db)],
	user_id: Annotated[int, Depends(get_current_user_id)],
):
	r = await db.execute(
		select(ContentSeries)
		.where(
			ContentSeries.id == series_id,
			ContentSeries.owner_id == user_id,
		)
	)
	series = r.scalar_one_or_none()
	if not series:
		raise HTTPException(
			status_code=status.HTTP_404_NOT_FOUND,
			details="Series not found",
		)
	updates = data.model_dump(exclude_unset=True)
	if "schedule_payload" in updates:
		updates["schedule_payload"] = _validate_schedule_payload(updates["schedule_payload"])
	for k, v in updates.items():
		setattr(series, k, v)
	await db.flush()

	try:
		member_posts = await apply_series_schedule_to_posts(db, series)
		await validate_spacing_for_series(db, user_id, member_posts)
	except HTTPException:
		await db.rollback()
		raise
	except ValueError as e:
		await db.rollback()
		raise HTTPException(
			status_code=status.HTTP_400_BAD_REQUEST,
			detail=str(e)
		) from e
	await db.commit()
	await db.refresh(series)
	return series

@router.delete("/{series_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_series(
	series_id: int,
	db: Annotated[AsyncSession, Depends(get_db)],
	user_id: Annotated[int, Depends(get_current_user_id)],
):
	r = await db.execute(
		select(ContentSeries)
		.where(
			ContentSeries.id == series_id,
			ContentSeries.owner_id == user_id,
		)
	)
	series = r.scalar_one_or_none()
	if not series:
		raise HTTPException(
			status_code=status.HTTP_404_NOT_FOUND,
			details="Series not found",
		)
	pr = await db.execute(select(Post).where(Post.series_id == series_id))
	for p in pr.scalars():
		p.series_id = None
		p.series_position = None
	await db.delete(series)
	await db.commit()
