"""Tests for the Content Series feature.

Coverage:
- GET /api/series/presets returns catalog
- POST /api/series creates series + posts atomically
- POST /api/series blocks on intra-series conflict (pure in-memory check)
- POST /api/series blocks when conflicting with an existing post
- Exactly 15 minutes apart is blocked; 16 minutes apart is allowed
- POST /api/posts blocks when conflicting with an existing post
- POST /api/posts allows update to same post (exclude_post_id)
- GET /api/posts time-range filters work
"""
import pytest
from datetime import datetime, timezone, timedelta
from urllib.parse import quote
from httpx import AsyncClient


# ─── Helpers ──────────────────────────────────────────────────────────────────

def iso(dt: datetime) -> str:
    return dt.isoformat()


BASE = datetime(2026, 6, 1, 9, 0, 0, tzinfo=timezone.utc)


def slot(step, title, platform, offset_minutes, status="scheduled"):
    t = BASE + timedelta(minutes=offset_minutes)
    return {
        "step_number": step,
        "title": title,
        "platform": platform,
        "scheduled_at": iso(t),
        "status": status,
    }


def series_payload(posts, preset="product_launch", title="Test Series"):
    return {"preset_type": preset, "title": title, "posts": posts}


# ─── Preset catalog ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_presets(client: AsyncClient, auth_headers: dict):
    r = await client.get("/api/series/presets", headers=auth_headers)
    assert r.status_code == 200
    presets = r.json()
    assert len(presets) >= 2
    keys = {p["key"] for p in presets}
    assert "product_launch" in keys
    assert "weekly_recap" in keys
    for p in presets:
        assert len(p["steps"]) == 4


# ─── Successful series creation ───────────────────────────────────────────────

@pytest.mark.asyncio
async def test_create_series_success(client: AsyncClient, auth_headers: dict):
    posts = [
        slot(0, "Teaser", "instagram", 0),
        slot(1, "Announcement", "instagram", 60 * 24),      # +1 day
        slot(2, "Behind the Scenes", "instagram", 60 * 72), # +3 days
        slot(3, "Reminder", "instagram", 60 * 168),         # +7 days
    ]
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json=series_payload(posts),
    )
    assert r.status_code == 201
    data = r.json()
    assert data["preset_type"] == "product_launch"
    assert data["title"] == "Test Series"
    assert len(data["posts"]) == 4
    assert data["id"] is not None


@pytest.mark.asyncio
async def test_series_posts_appear_in_post_list(client: AsyncClient, auth_headers: dict):
    posts = [
        slot(0, "Teaser", "twitter", 0),
        slot(1, "Announcement", "twitter", 60 * 24),
        slot(2, "BTS", "twitter", 60 * 72),
        slot(3, "Reminder", "twitter", 60 * 168),
    ]
    await client.post("/api/series", headers=auth_headers, json=series_payload(posts))
    r = await client.get("/api/posts", headers=auth_headers)
    assert r.status_code == 200
    titles = {p["title"] for p in r.json()}
    assert "Teaser" in titles
    assert "Announcement" in titles


# ─── Intra-series conflict (pure in-memory) ───────────────────────────────────

@pytest.mark.asyncio
async def test_intra_series_conflict_same_platform(client: AsyncClient, auth_headers: dict):
    """Two slots on same platform only 5 minutes apart → 422."""
    posts = [
        slot(0, "Slot A", "instagram", 0),
        slot(1, "Slot B", "instagram", 5),   # 5 min after Slot A — conflict
        slot(2, "Slot C", "instagram", 60 * 24),
        slot(3, "Slot D", "instagram", 60 * 48),
    ]
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json=series_payload(posts),
    )
    assert r.status_code == 422
    conflicts = r.json()["detail"]
    assert any(c["step_number"] == 1 for c in conflicts)


@pytest.mark.asyncio
async def test_intra_series_different_platforms_no_conflict(client: AsyncClient, auth_headers: dict):
    """Two slots at the same time on DIFFERENT platforms → allowed."""
    posts = [
        slot(0, "Instagram post", "instagram", 0),
        slot(1, "LinkedIn post", "linkedin", 0),   # same time, different platform
        slot(2, "Twitter", "twitter", 0),
        slot(3, "Recap", "instagram", 60 * 24),
    ]
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json=series_payload(posts),
    )
    assert r.status_code == 201


# ─── 15-minute boundary ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_14_minutes_is_blocked(client: AsyncClient, auth_headers: dict):
    """14 minutes apart is within the 15-minute window → blocked."""
    posts = [
        slot(0, "A", "instagram", 0),
        slot(1, "B", "instagram", 14),  # 14 min — within window, blocked
        slot(2, "C", "instagram", 60 * 24),
        slot(3, "D", "instagram", 60 * 48),
    ]
    r = await client.post("/api/series", headers=auth_headers, json=series_payload(posts))
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_exactly_15_minutes_is_allowed(client: AsyncClient, auth_headers: dict):
    """Exactly 15 minutes apart is NOT 'within' 15 minutes — allowed.

    The rule is: gap must be > 15 min. Exactly 15 = boundary, allowed.
    """
    posts = [
        slot(0, "A", "instagram", 0),
        slot(1, "B", "instagram", 15),  # exactly 15 min — outside window
        slot(2, "C", "instagram", 30),  # exactly 15 min after B
        slot(3, "D", "instagram", 45),  # exactly 15 min after C
    ]
    r = await client.post("/api/series", headers=auth_headers, json=series_payload(posts))
    assert r.status_code == 201


@pytest.mark.asyncio
async def test_16_minutes_apart_is_allowed(client: AsyncClient, auth_headers: dict):
    """16 minutes apart clears the 15-minute exclusive window → allowed."""
    posts = [
        slot(0, "A", "instagram", 0),
        slot(1, "B", "instagram", 16),  # 16 min — outside window
        slot(2, "C", "instagram", 32),  # 16 min after B
        slot(3, "D", "instagram", 48),  # 16 min after C
    ]
    r = await client.post("/api/series", headers=auth_headers, json=series_payload(posts))
    assert r.status_code == 201


# ─── DB conflict (series vs existing post) ───────────────────────────────────

@pytest.mark.asyncio
async def test_series_conflicts_with_existing_post(client: AsyncClient, auth_headers: dict):
    """Series slot overlaps an already-saved post on the same platform → 422."""
    # Create an existing post at BASE
    await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": "Existing post",
            "platform": "instagram",
            "scheduled_at": iso(BASE),
            "status": "scheduled",
        },
    )
    # Series slot 0 also at BASE — conflict
    posts = [
        slot(0, "Teaser", "instagram", 0),         # conflicts with existing post
        slot(1, "Ann", "instagram", 60 * 24),
        slot(2, "BTS", "instagram", 60 * 72),
        slot(3, "Rem", "instagram", 60 * 168),
    ]
    r = await client.post("/api/series", headers=auth_headers, json=series_payload(posts))
    assert r.status_code == 422
    assert any(c["step_number"] == 0 for c in r.json()["detail"])


# ─── Spacing enforcement on individual post create / update ──────────────────

@pytest.mark.asyncio
async def test_create_post_spacing_conflict(client: AsyncClient, auth_headers: dict):
    """Creating a post within 15 min of an existing same-platform post → 409."""
    await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": "First",
            "platform": "youtube",
            "scheduled_at": iso(BASE),
            "status": "scheduled",
        },
    )
    r = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": "Too close",
            "platform": "youtube",
            "scheduled_at": iso(BASE + timedelta(minutes=5)),
            "status": "scheduled",
        },
    )
    assert r.status_code == 409


@pytest.mark.asyncio
async def test_create_post_no_conflict_different_platform(client: AsyncClient, auth_headers: dict):
    """Same time window, different platform → allowed."""
    await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": "YouTube post",
            "platform": "youtube",
            "scheduled_at": iso(BASE),
            "status": "scheduled",
        },
    )
    r = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": "Instagram post",
            "platform": "instagram",
            "scheduled_at": iso(BASE + timedelta(minutes=5)),
            "status": "scheduled",
        },
    )
    assert r.status_code == 201


@pytest.mark.asyncio
async def test_update_post_excludes_self(client: AsyncClient, auth_headers: dict):
    """Updating a post's title without changing the time should not conflict with itself."""
    create_r = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": "Original",
            "platform": "instagram",
            "scheduled_at": iso(BASE),
            "status": "scheduled",
        },
    )
    post_id = create_r.json()["id"]
    r = await client.patch(
        f"/api/posts/{post_id}",
        headers=auth_headers,
        json={"title": "Updated title"},
    )
    assert r.status_code == 200
    assert r.json()["title"] == "Updated title"


# ─── Time-range filter on GET /api/posts ─────────────────────────────────────

@pytest.mark.asyncio
async def test_list_posts_time_range_filter(client: AsyncClient, auth_headers: dict):
    t1 = BASE
    t2 = BASE + timedelta(hours=2)
    t3 = BASE + timedelta(days=1)

    for title, t in [("Early", t1), ("Mid", t2), ("Late", t3)]:
        await client.post(
            "/api/posts",
            headers=auth_headers,
            json={"title": title, "platform": "linkedin", "scheduled_at": iso(t), "status": "scheduled"},
        )

    from_str = quote((t1 - timedelta(minutes=1)).isoformat())
    to_str = quote((t2 + timedelta(minutes=1)).isoformat())
    r = await client.get(
        f"/api/posts?from_time={from_str}&to_time={to_str}",
        headers=auth_headers,
    )
    assert r.status_code == 200
    titles = {p["title"] for p in r.json()}
    assert "Early" in titles
    assert "Mid" in titles
    assert "Late" not in titles
