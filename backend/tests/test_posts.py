import pytest
from datetime import datetime, timedelta, timezone
from httpx import AsyncClient


def future(minutes=0):
    return (datetime.now(timezone.utc) + timedelta(days=1, minutes=minutes)).isoformat()


async def make_post(client, headers, title="Test", platform="twitter", status="draft", scheduled_at=None):
    """Helper to create a post and return the response JSON."""
    r = await client.post(
        "/api/posts",
        headers=headers,
        json={"title": title, "platform": platform, "status": status, "scheduled_at": scheduled_at},
    )
    assert r.status_code == 201
    return r.json()


async def make_series_post(client, headers, title="Test", platform="twitter", scheduled_at=None):
    """Helper to create a scheduled post, put it in a series, and return the post ID and series ID."""
    post = await make_post(client, headers, title, platform, "scheduled", scheduled_at or future(0))
    s = await client.post(
        "/api/series",
        headers=headers,
        json={"name": f"Series for {title}", "platform": platform, "existing_post_ids": [post["id"]]},
    )
    assert s.status_code == 201
    return post["id"], s.json()["id"]


@pytest.mark.asyncio
async def test_list_posts_empty(client: AsyncClient, auth_headers: dict):
    r = await client.get("/api/posts", headers=auth_headers)
    assert r.status_code == 200
    assert r.json() == []


@pytest.mark.asyncio
async def test_create_post(client: AsyncClient, auth_headers: dict):
    r = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": "My first post",
            "platform": "youtube",
            "status": "draft",
        },
    )
    assert r.status_code == 201
    data = r.json()
    assert data["title"] == "My first post"
    assert data["platform"] == "youtube"
    assert data["status"] == "draft"
    assert "id" in data
    assert "owner_id" in data


@pytest.mark.asyncio
async def test_list_posts_returns_own(client: AsyncClient, auth_headers: dict):
    await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "Post A", "platform": "instagram", "status": "draft"},
    )
    r = await client.get("/api/posts", headers=auth_headers)
    assert r.status_code == 200
    posts = r.json()
    assert len(posts) == 1
    assert posts[0]["title"] == "Post A"


@pytest.mark.asyncio
async def test_get_post(client: AsyncClient, auth_headers: dict):
    create = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "Get me", "platform": "twitter", "status": "scheduled"},
    )
    post_id = create.json()["id"]
    r = await client.get(f"/api/posts/{post_id}", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["title"] == "Get me"
    assert r.json()["platform"] == "twitter"


@pytest.mark.asyncio
async def test_update_post(client: AsyncClient, auth_headers: dict):
    create = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "Original", "platform": "youtube", "status": "draft"},
    )
    post_id = create.json()["id"]
    r = await client.patch(
        f"/api/posts/{post_id}",
        headers=auth_headers,
        json={"title": "Updated title", "status": "scheduled"},
    )
    assert r.status_code == 200
    assert r.json()["title"] == "Updated title"
    assert r.json()["status"] == "scheduled"
    assert r.json()["platform"] == "youtube"


@pytest.mark.asyncio
async def test_delete_post(client: AsyncClient, auth_headers: dict):
    create = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "To delete", "platform": "tiktok", "status": "draft"},
    )
    post_id = create.json()["id"]
    r = await client.delete(f"/api/posts/{post_id}", headers=auth_headers)
    assert r.status_code == 204
    get_r = await client.get(f"/api/posts/{post_id}", headers=auth_headers)
    assert get_r.status_code == 404


@pytest.mark.asyncio
async def test_posts_require_auth(client: AsyncClient):
    r = await client.get("/api/posts")
    assert r.status_code == 401

    r = await client.post(
        "/api/posts",
        json={"title": "No auth", "platform": "youtube", "status": "draft"},
    )
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_get_post_404(client: AsyncClient, auth_headers: dict):
    r = await client.get("/api/posts/99999", headers=auth_headers)
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_filter_posts_by_status(client: AsyncClient, auth_headers: dict):
    await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "Draft", "platform": "youtube", "status": "draft"},
    )
    await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "Scheduled", "platform": "youtube", "status": "scheduled"},
    )
    r = await client.get("/api/posts?status=draft", headers=auth_headers)
    assert r.status_code == 200
    posts = r.json()
    assert len(posts) == 1
    assert posts[0]["status"] == "draft"


# ── 15-minute platform gap ──


@pytest.mark.asyncio
async def test_create_post_15min_conflict(client: AsyncClient, auth_headers: dict):
    await make_post(client, auth_headers, "First", "twitter", "scheduled", future(0))
    r = await client.post(
        "/api/posts", headers=auth_headers,
        json={"title": "Too close", "platform": "twitter", "scheduled_at": future(5), "status": "scheduled"},
    )
    assert r.status_code == 409


@pytest.mark.asyncio
async def test_create_post_different_platform_no_conflict(client: AsyncClient, auth_headers: dict):
    await make_post(client, auth_headers, "Twitter", "twitter", "scheduled", future(0))
    r = await client.post(
        "/api/posts", headers=auth_headers,
        json={"title": "Instagram", "platform": "instagram", "scheduled_at": future(0), "status": "scheduled"},
    )
    assert r.status_code == 201


@pytest.mark.asyncio
async def test_update_post_15min_conflict(client: AsyncClient, auth_headers: dict):
    await make_post(client, auth_headers, "Existing", "twitter", "scheduled", future(0))
    far = await make_post(client, auth_headers, "Far away", "twitter", "scheduled", future(60))
    r = await client.patch(
        f"/api/posts/{far['id']}", headers=auth_headers,
        json={"scheduled_at": future(5)},
    )
    assert r.status_code == 409


# ── Series post constraints ──


@pytest.mark.asyncio
async def test_series_post_cannot_change_platform(client: AsyncClient, auth_headers: dict):
    post_id, _ = await make_series_post(client, auth_headers)
    r = await client.patch(
        f"/api/posts/{post_id}", headers=auth_headers,
        json={"platform": "instagram"},
    )
    assert r.status_code == 422
    assert "platform" in r.json()["detail"].lower()


@pytest.mark.asyncio
async def test_series_post_status_transitions(client: AsyncClient, auth_headers: dict):
    post_id, _ = await make_series_post(client, auth_headers)

    # Can't go to draft
    r = await client.patch(
        f"/api/posts/{post_id}", headers=auth_headers,
        json={"status": "draft"},
    )
    assert r.status_code == 422

    # Can go to published or failed
    for s in ("published", "failed"):
        await client.patch(
            f"/api/posts/{post_id}", headers=auth_headers,
            json={"status": "scheduled"},
        )
        r = await client.patch(
            f"/api/posts/{post_id}", headers=auth_headers,
            json={"status": s},
        )
        assert r.status_code == 200
        assert r.json()["status"] == s


@pytest.mark.asyncio
async def test_series_post_cannot_reschedule_before_start_date(client: AsyncClient, auth_headers: dict):
    early = await make_post(client, auth_headers, "Early", "twitter", "scheduled", future(0))
    late = await make_post(client, auth_headers, "Late", "twitter", "scheduled", future(1440))
    await client.post(
        "/api/series", headers=auth_headers,
        json={"name": "Test", "platform": "twitter", "existing_post_ids": [early["id"], late["id"]]},
    )

    # Before start_date → rejected
    before_start = (datetime.now(timezone.utc) + timedelta(days=1, minutes=-60)).isoformat()
    r = await client.patch(
        f"/api/posts/{late['id']}", headers=auth_headers,
        json={"scheduled_at": before_start},
    )
    assert r.status_code == 422
    assert "before the series start date" in r.json()["detail"]

    # After start_date → allowed
    r = await client.patch(
        f"/api/posts/{late['id']}", headers=auth_headers,
        json={"scheduled_at": future(2880)},
    )
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_deleting_last_post_auto_deletes_series(client: AsyncClient, auth_headers: dict):
    post_id, series_id = await make_series_post(client, auth_headers)

    r = await client.delete(f"/api/posts/{post_id}", headers=auth_headers)
    assert r.status_code == 204

    # Series should be auto-deleted
    r = await client.get(f"/api/series/{series_id}", headers=auth_headers)
    assert r.status_code == 404
