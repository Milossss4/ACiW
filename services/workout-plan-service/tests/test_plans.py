from uuid import uuid4

import pytest
from app.db.models import Base
from app.db.session import get_db
from app.main import app, kafka_producer
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


@pytest.mark.asyncio
async def test_create_public_plan_and_clone() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    kafka_producer._enabled = False

    author_headers = {"X-User-Id": str(uuid4()), "X-User-Username": "jan"}
    cloner_headers = {"X-User-Id": str(uuid4()), "X-User-Username": "anna"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        ex_resp = await client.post(
            "/api/v1/exercises",
            headers=author_headers,
            json={"name": "Incline Dumbbell Press", "muscle_group": "chest", "equipment": "dumbbell"},
        )
        assert ex_resp.status_code == 201
        ex_id = ex_resp.json()["id"]

        plan_resp = await client.post(
            "/api/v1/plans",
            headers=author_headers,
            json={
                "title": "Push Pull Legs 3x",
                "difficulty": "intermediate",
                "visibility": "PUBLIC",
                "days": [
                    {
                        "day_order": 1,
                        "name": "Push",
                        "exercises": [
                            {
                                "exercise_id": ex_id,
                                "exercise_order": 1,
                                "target_sets": 4,
                                "target_reps_min": 6,
                                "target_reps_max": 10,
                                "rest_seconds": 120,
                            }
                        ],
                    }
                ],
            },
        )
        assert plan_resp.status_code == 201
        plan_id = plan_resp.json()["id"]

        clone_resp = await client.post(f"/api/v1/plans/{plan_id}/clone", headers=cloner_headers)
        assert clone_resp.status_code == 201
        cloned = clone_resp.json()
        assert cloned["source_plan_id"] == plan_id
        assert cloned["visibility"] == "PRIVATE"
        assert len(cloned["days"]) == 1

        orig_after = await client.get(f"/api/v1/plans/{plan_id}")
        assert orig_after.json()["clone_count"] == 1

    app.dependency_overrides.clear()
    await engine.dispose()
