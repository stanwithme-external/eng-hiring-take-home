import pytest
from datetime import datetime, timedelta, timezone
from httpx import AsyncClient


def future(minutes=0):
    """Return an ISO timestamp `minutes` from now."""
    return (datetime.now(timezone.utc) + timedelta(days=1, minutes=minutes)).isoformat()


async def create_scheduled_post(client, auth_headers, title, platform, scheduled_at):
    """Helper to create a scheduled post and return its ID."""
    r = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": title,
            "platform": platform,
            "scheduled_at": scheduled_at,
            "status": "scheduled",
        },
    )
    assert r.status_code == 201
    return r.json()["id"]


@pytest.mark.asyncio
async def test_create_series(client: AsyncClient, auth_headers: dict):
    ids = [
        await create_scheduled_post(client, auth_headers, "Teaser", "twitter", future(0)),
        await create_scheduled_post(client, auth_headers, "Announcement", "twitter", future(1440)),
        await create_scheduled_post(client, auth_headers, "Follow-up", "twitter", future(2880)),
    ]
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={
            "name": "Launch Week",
            "platform": "twitter",
            "existing_post_ids": ids,
        },
    )
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "Launch Week"
    assert data["platform"] == "twitter"
    assert data["post_count"] == 3
    assert len(data["posts"]) == 3
    # start_date should be the earliest post
    assert data["posts"][0]["series_id"] == data["id"]


@pytest.mark.asyncio
async def test_start_date_is_earliest_post(client: AsyncClient, auth_headers: dict):
    early = future(0)
    late = future(1440)
    ids = [
        await create_scheduled_post(client, auth_headers, "Late", "twitter", late),
        await create_scheduled_post(client, auth_headers, "Early", "twitter", early),
    ]
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "Test", "platform": "twitter", "existing_post_ids": ids},
    )
    assert r.status_code == 201
    # start_date should match the early post's time
    start = datetime.fromisoformat(r.json()["start_date"]).replace(tzinfo=None)
    expected = datetime.fromisoformat(early).replace(tzinfo=None)
    assert abs((start - expected).total_seconds()) < 2


@pytest.mark.asyncio
async def test_reject_wrong_platform(client: AsyncClient, auth_headers: dict):
    post_id = await create_scheduled_post(client, auth_headers, "Insta", "instagram", future())
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "Wrong", "platform": "twitter", "existing_post_ids": [post_id]},
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_reject_published_post(client: AsyncClient, auth_headers: dict):
    r = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "Done", "platform": "twitter", "scheduled_at": future(), "status": "published"},
    )
    post_id = r.json()["id"]
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "Nope", "platform": "twitter", "existing_post_ids": [post_id]},
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_reject_post_already_in_series(client: AsyncClient, auth_headers: dict):
    post_id = await create_scheduled_post(client, auth_headers, "Taken", "twitter", future())
    await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "First", "platform": "twitter", "existing_post_ids": [post_id]},
    )
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "Second", "platform": "twitter", "existing_post_ids": [post_id]},
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_list_series(client: AsyncClient, auth_headers: dict):
    id1 = await create_scheduled_post(client, auth_headers, "P1", "twitter", future())
    id2 = await create_scheduled_post(client, auth_headers, "P2", "youtube", future())
    await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "Series A", "platform": "twitter", "existing_post_ids": [id1]},
    )
    await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "Series B", "platform": "youtube", "existing_post_ids": [id2]},
    )
    r = await client.get("/api/series", headers=auth_headers)
    assert r.status_code == 200
    assert len(r.json()) == 2

    r = await client.get("/api/series?platform=twitter", headers=auth_headers)
    assert r.status_code == 200
    assert len(r.json()) == 1
    assert r.json()[0]["name"] == "Series A"


@pytest.mark.asyncio
async def test_get_series(client: AsyncClient, auth_headers: dict):
    ids = [
        await create_scheduled_post(client, auth_headers, "First", "tiktok", future(0)),
        await create_scheduled_post(client, auth_headers, "Second", "tiktok", future(1440)),
    ]
    create = await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "Detail", "platform": "tiktok", "existing_post_ids": ids},
    )
    series_id = create.json()["id"]
    r = await client.get(f"/api/series/{series_id}", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["name"] == "Detail"
    assert len(r.json()["posts"]) == 2


@pytest.mark.asyncio
async def test_delete_series_detaches_posts(client: AsyncClient, auth_headers: dict):
    post_id = await create_scheduled_post(client, auth_headers, "Kept", "linkedin", future())
    create = await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "To Delete", "platform": "linkedin", "existing_post_ids": [post_id]},
    )
    series_id = create.json()["id"]

    r = await client.delete(f"/api/series/{series_id}", headers=auth_headers)
    assert r.status_code == 204

    r = await client.get(f"/api/series/{series_id}", headers=auth_headers)
    assert r.status_code == 404

    # Post should still exist, now detached from series
    r = await client.get(f"/api/posts/{post_id}", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["series_id"] is None


@pytest.mark.asyncio
async def test_series_requires_auth(client: AsyncClient):
    r = await client.get("/api/series")
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_empty_series_rejected(client: AsyncClient, auth_headers: dict):
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "Empty", "platform": "twitter", "existing_post_ids": []},
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_rename_series(client: AsyncClient, auth_headers: dict):
    post_id = await create_scheduled_post(client, auth_headers, "P1", "twitter", future())
    create = await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "Old Name", "platform": "twitter", "existing_post_ids": [post_id]},
    )
    series_id = create.json()["id"]

    r = await client.patch(
        f"/api/series/{series_id}",
        headers=auth_headers,
        json={"name": "New Name"},
    )
    assert r.status_code == 200
    assert r.json()["name"] == "New Name"

    # Verify it persisted
    r = await client.get(f"/api/series/{series_id}", headers=auth_headers)
    assert r.json()["name"] == "New Name"


@pytest.mark.asyncio
async def test_reject_duplicate_series_name_same_platform(client: AsyncClient, auth_headers: dict):
    id1 = await create_scheduled_post(client, auth_headers, "P1", "twitter", future(0))
    id2 = await create_scheduled_post(client, auth_headers, "P2", "twitter", future(1440))
    await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "My Series", "platform": "twitter", "existing_post_ids": [id1]},
    )
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "My Series", "platform": "twitter", "existing_post_ids": [id2]},
    )
    assert r.status_code == 409


@pytest.mark.asyncio
async def test_allow_duplicate_series_name_different_platform(client: AsyncClient, auth_headers: dict):
    id1 = await create_scheduled_post(client, auth_headers, "P1", "twitter", future(0))
    id2 = await create_scheduled_post(client, auth_headers, "P2", "instagram", future(1440))
    await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "My Series", "platform": "twitter", "existing_post_ids": [id1]},
    )
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "My Series", "platform": "instagram", "existing_post_ids": [id2]},
    )
    assert r.status_code == 201


@pytest.mark.asyncio
async def test_reject_empty_name_on_rename(client: AsyncClient, auth_headers: dict):
    post_id = await create_scheduled_post(client, auth_headers, "P1", "twitter", future())
    create = await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "Valid Name", "platform": "twitter", "existing_post_ids": [post_id]},
    )
    series_id = create.json()["id"]

    r = await client.patch(
        f"/api/series/{series_id}",
        headers=auth_headers,
        json={"name": "   "},
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_reject_duplicate_name_on_rename(client: AsyncClient, auth_headers: dict):
    id1 = await create_scheduled_post(client, auth_headers, "P1", "twitter", future(0))
    id2 = await create_scheduled_post(client, auth_headers, "P2", "twitter", future(1440))
    await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "Series A", "platform": "twitter", "existing_post_ids": [id1]},
    )
    create = await client.post(
        "/api/series",
        headers=auth_headers,
        json={"name": "Series B", "platform": "twitter", "existing_post_ids": [id2]},
    )
    series_b_id = create.json()["id"]

    r = await client.patch(
        f"/api/series/{series_b_id}",
        headers=auth_headers,
        json={"name": "Series A"},
    )
    assert r.status_code == 409
