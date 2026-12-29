from uuid import uuid4

import pytest
from app.db.models import Base
from app.db.session import get_db
from app.main import app
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


@pytest.mark.asyncio
async def test_body_metrics_upsert_and_trends() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    headers = {"X-User-Id": str(uuid4()), "X-User-Username": "jan"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r1 = await client.post(
            "/api/v1/body-metrics",
            headers=headers,
            json={"measured_at": "2026-12-01", "weight_kg": 84.5, "waist_cm": 86.0},
        )
        assert r1.status_code == 201

        r2 = await client.post(
            "/api/v1/body-metrics",
            headers=headers,
            json={"measured_at": "2026-12-15", "weight_kg": 83.2, "waist_cm": 84.5},
        )
        assert r2.status_code == 201

        trends = await client.get("/api/v1/body-metrics/trends?range=all", headers=headers)
        assert trends.status_code == 200
        data = trends.json()
        assert len(data["points"]) == 2
        assert data["weight_delta_kg"] == -1.3
        assert data["waist_delta_cm"] == -1.5

    app.dependency_overrides.clear()
    await engine.dispose()
