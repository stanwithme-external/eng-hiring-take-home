from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.content_series import ContentSeries
from app.models.post import Post
from app.schemas.schedule_payload import parse_schedule_payload, compute_post_scheduled_at

async def recompute_one_post_from_series(
	db: AsyncSession,
	post: Post,
) -> None:
	"""
	If post belongs to a non-manual series
	Recompute scheduled_at for a post from series anchor + schedule_payload.
	"""
	if post.series_id is None:
		return
	r = await db.execute(
		select(ContentSeries)
		.where(ContentSeries.id == post.series_id)
	)
	series = r.scalar_one_or_none()
	if series is None:
		return
	payload = parse_schedule_payload(dict(series.schedule_payload))
	if payload.pattern == "manual":
		return
	new_schedule = compute_post_scheduled_at(
		series.starts_at,
		payload,
		post.series_position
	)
	if new_schedule is not None:
		post.scheduled_at = new_schedule
	await db.flush()


async def apply_series_schedule_to_member_posts(
	db: AsyncSession,
	series: ContentSeries,
) -> None:
	"""
	Update member posts scheduled_at from series anchor + schedule_payload.
	Flushes
	"""
	payload = parse_schedule_payload(dict(series.schedule_payload))
	if payload.pattern == "manual":
		return
	r = await db.execute(
		select(Post)
		.where(Post.series_id == series.id)
		.order_by(Post.series_position.asc().nulls_last(), Post.id.asc())
	)
	posts = list(r.scalars().all())
	for post in posts:
		new_schedule = await compute_post_scheduled_at(
			series.starts_at,
			payload,
			post.series_position
		)
		if new_schedule is not None:
			post.scheduled_at = new_schedule
	await db.flush()
	return posts
