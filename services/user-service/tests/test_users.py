from uuid import uuid4

import pytest
from app.db.models import Base
from app.db.session import get_db
from app.main import app, kafka_producer
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


@pytest.mark.asyncio
async def test_user_profile_and_follow_flow() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    kafka_producer._enabled = False

    user_a = str(uuid4())
    user_b = str(uuid4())
    headers_a = {"X-User-Id": user_a, "X-User-Username": "jan", "X-User-Email": "jan@test.local"}
    headers_b = {"X-User-Id": user_b, "X-User-Username": "anna", "X-User-Email": "anna@test.local"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r1 = await client.get("/api/v1/users/me", headers=headers_a)
        assert r1.status_code == 200
        assert r1.json()["username"] == "jan"

        r2 = await client.get("/api/v1/users/me", headers=headers_b)
        assert r2.status_code == 200

        r_patch = await client.patch(
            "/api/v1/users/me",
            headers=headers_a,
            json={"display_name": "Jan Kowalski", "bio": "Powerlifting & Hypertrophy"},
        )
        assert r_patch.status_code == 200
        assert r_patch.json()["bio"] == "Powerlifting & Hypertrophy"

        r_follow = await client.post(f"/api/v1/users/{user_b}/follow", headers=headers_a)
        assert r_follow.status_code == 200
        assert r_follow.json()["following"] is True
        assert r_follow.json()["followers_count"] == 1

        r_unfollow = await client.delete(f"/api/v1/users/{user_b}/follow", headers=headers_a)
        assert r_unfollow.status_code == 200
        assert r_unfollow.json()["following"] is False
        assert r_unfollow.json()["followers_count"] == 0

    app.dependency_overrides.clear()
    await engine.dispose()
