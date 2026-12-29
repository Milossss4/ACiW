from uuid import uuid4

import pytest
from app.db.models import Base
from app.db.session import get_db
from app.main import app, kafka_producer, process_kafka_event
from httpx import ASGITransport, AsyncClient
from shared.events import EventEnvelope, Topics
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


@pytest.mark.asyncio
async def test_feed_event_projection_likes_and_comments() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    kafka_producer._enabled = False

    author_id = uuid4()
    viewer_id = uuid4()
    plan_id = uuid4()
    session_id = uuid4()

    async with session_factory() as db:
        await process_kafka_event(
            db,
            Topics.PLAN_PUBLISHED,
            EventEnvelope(
                event_type=Topics.PLAN_PUBLISHED,
                producer="workout-plan-service",
                payload={
                    "plan_id": str(plan_id),
                    "author_id": str(author_id),
                    "author_username": "jan",
                    "author_display_name": "Jan Kowalski",
                    "title": "FBW 3x/tydzień",
                    "description": "Klasyczny plan FBW",
                    "difficulty": "beginner",
                    "visibility": "PUBLIC",
                    "version": 1,
                    "clone_count": 0,
                    "days_count": 3,
                    "days": [{"day_order": 1, "name": "FBW A", "exercises_count": 5}],
                },
            ),
        )
        await process_kafka_event(
            db,
            Topics.WORKOUT_COMPLETED,
            EventEnvelope(
                event_type=Topics.WORKOUT_COMPLETED,
                producer="training-log-service",
                payload={
                    "session_id": str(session_id),
                    "user_id": str(author_id),
                    "author_username": "jan",
                    "author_display_name": "Jan Kowalski",
                    "title": "Push Day",
                    "notes": "Nowy rekord!",
                    "is_public": True,
                    "duration_seconds": 3600,
                    "total_volume_kg": 10500.0,
                    "total_sets": 16,
                    "pr_count": 1,
                    "prs": [],
                    "exercises": [],
                },
            ),
        )

    viewer_headers = {"X-User-Id": str(viewer_id), "X-User-Username": "anna"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        feed = await client.get("/api/v1/feed?scope=all&type=all", headers=viewer_headers)
        assert feed.status_code == 200
        items = feed.json()["items"]
        assert len(items) == 2

        plans_only = await client.get("/api/v1/feed?scope=all&type=plan")
        assert len(plans_only.json()["items"]) == 1
        post_id = plans_only.json()["items"][0]["id"]

        like = await client.post(f"/api/v1/feed/posts/{post_id}/like", headers=viewer_headers)
        assert like.status_code == 200
        assert like.json()["likes_count"] == 1

        comment = await client.post(
            f"/api/v1/feed/posts/{post_id}/comments",
            headers=viewer_headers,
            json={"content": "Super plan, klonuję!"},
        )
        assert comment.status_code == 201

        comments = await client.get(f"/api/v1/feed/posts/{post_id}/comments")
        assert len(comments.json()) == 1

    app.dependency_overrides.clear()
    await engine.dispose()
