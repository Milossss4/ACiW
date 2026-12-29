from uuid import uuid4

import pytest
from app.db.models import Base
from app.db.session import get_db
from app.main import app, kafka_producer
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


@pytest.mark.asyncio
async def test_workout_session_volume_and_pr_detection() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    kafka_producer._enabled = False

    headers = {"X-User-Id": str(uuid4()), "X-User-Username": "jan"}
    bench_id = str(uuid4())

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        s_resp = await client.post(
            "/api/v1/workouts/sessions",
            headers=headers,
            json={
                "title": "Push Day",
                "exercises": [{"exercise_id": bench_id, "exercise_name": "Bench Press"}],
            },
        )
        assert s_resp.status_code == 201
        session_id = s_resp.json()["id"]
        se_id = s_resp.json()["exercises"][0]["id"]

        set1 = await client.post(
            f"/api/v1/workouts/sessions/{session_id}/exercises/{se_id}/sets",
            headers=headers,
            json={"reps": 5, "weight_kg": 100.0, "set_type": "WORKING"},
        )
        assert set1.status_code == 201

        set2 = await client.post(
            f"/api/v1/workouts/sessions/{session_id}/exercises/{se_id}/sets",
            headers=headers,
            json={"reps": 5, "weight_kg": 105.0, "set_type": "WORKING"},
        )
        assert set2.status_code == 201

        done = await client.post(
            f"/api/v1/workouts/sessions/{session_id}/complete",
            headers=headers,
            json={"is_public": True, "notes": "Świetna sesja!"},
        )
        assert done.status_code == 200
        payload = done.json()
        assert payload["total_volume_kg"] == 1025.0
        assert payload["total_sets"] == 2
        assert payload["pr_count"] >= 3
        assert payload["is_public"] is True

        hist = await client.get(f"/api/v1/workouts/exercises/{bench_id}/history", headers=headers)
        assert hist.status_code == 200
        assert len(hist.json()) == 1

    app.dependency_overrides.clear()
    await engine.dispose()
