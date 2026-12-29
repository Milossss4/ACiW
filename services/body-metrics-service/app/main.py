import logging
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, status
from shared.auth import CurrentUser, get_current_user
from shared.health import create_health_router
from shared.logging import CorrelationIdMiddleware, configure_logging
from shared.metrics import setup_metrics
from shared.pagination import PaginatedResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Base, BodyMeasurement
from app.db.session import check_db_ready, engine, get_db
from app.schemas import BodyMeasurementOut, BodyMeasurementUpsert, MetricTrendsOut

configure_logging(settings.service_name, settings.log_level)
logger = logging.getLogger(__name__)


def _to_out(m: BodyMeasurement) -> BodyMeasurementOut:
    return BodyMeasurementOut(
        id=m.id,
        user_id=m.user_id,
        measured_at=m.measured_at,
        weight_kg=float(m.weight_kg) if m.weight_kg is not None else None,
        chest_cm=float(m.chest_cm) if m.chest_cm is not None else None,
        biceps_cm=float(m.biceps_cm) if m.biceps_cm is not None else None,
        waist_cm=float(m.waist_cm) if m.waist_cm is not None else None,
        thigh_cm=float(m.thigh_cm) if m.thigh_cm is not None else None,
        calf_cm=float(m.calf_cm) if m.calf_cm is not None else None,
        notes=m.notes,
        created_at=m.created_at,
        updated_at=m.updated_at,
    )


def _calc_delta(points: list[BodyMeasurementOut], field: str) -> float | None:
    vals = [getattr(p, field) for p in points if getattr(p, field) is not None]
    if len(vals) < 2:
        return None
    return round(float(vals[-1]) - float(vals[0]), 2)


router = APIRouter(prefix="/api/v1/body-metrics", tags=["Body Metrics"])


@router.get("", response_model=PaginatedResponse[BodyMeasurementOut])
async def list_measurements(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[BodyMeasurementOut]:
    stmt = select(BodyMeasurement).where(BodyMeasurement.user_id == current.id)
    count_stmt = (
        select(func.count()).select_from(BodyMeasurement).where(BodyMeasurement.user_id == current.id)
    )
    if from_date:
        stmt = stmt.where(BodyMeasurement.measured_at >= from_date)
        count_stmt = count_stmt.where(BodyMeasurement.measured_at >= from_date)
    if to_date:
        stmt = stmt.where(BodyMeasurement.measured_at <= to_date)
        count_stmt = count_stmt.where(BodyMeasurement.measured_at <= to_date)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        await db.execute(
            stmt.order_by(BodyMeasurement.measured_at.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()
    return PaginatedResponse(
        items=[_to_out(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=BodyMeasurementOut, status_code=status.HTTP_201_CREATED)
async def upsert_measurement(
    body: BodyMeasurementUpsert,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BodyMeasurementOut:
    existing = (
        await db.execute(
            select(BodyMeasurement).where(
                BodyMeasurement.user_id == current.id,
                BodyMeasurement.measured_at == body.measured_at,
            )
        )
    ).scalar_one_or_none()

    if existing is None:
        item = BodyMeasurement(
            user_id=current.id,
            measured_at=body.measured_at,
            weight_kg=body.weight_kg,
            chest_cm=body.chest_cm,
            biceps_cm=body.biceps_cm,
            waist_cm=body.waist_cm,
            thigh_cm=body.thigh_cm,
            calf_cm=body.calf_cm,
            notes=body.notes,
        )
        db.add(item)
    else:
        item = existing
        item.weight_kg = body.weight_kg
        item.chest_cm = body.chest_cm
        item.biceps_cm = body.biceps_cm
        item.waist_cm = body.waist_cm
        item.thigh_cm = body.thigh_cm
        item.calf_cm = body.calf_cm
        item.notes = body.notes
        item.updated_at = datetime.now(UTC)

    await db.commit()
    await db.refresh(item)
    return _to_out(item)


@router.delete("/{measurement_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_measurement(
    measurement_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    item = await db.get(BodyMeasurement, measurement_id)
    if item is None or item.user_id != current.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Measurement not found")
    await db.delete(item)
    await db.commit()


@router.get("/trends", response_model=MetricTrendsOut)
async def get_trends(
    range_param: Literal["30d", "90d", "365d", "all"] = Query(default="90d", alias="range"),
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MetricTrendsOut:
    stmt = select(BodyMeasurement).where(BodyMeasurement.user_id == current.id)
    days_map = {"30d": 30, "90d": 90, "365d": 365}
    if range_param in days_map:
        since = date.today() - timedelta(days=days_map[range_param])
        stmt = stmt.where(BodyMeasurement.measured_at >= since)

    rows = (await db.execute(stmt.order_by(BodyMeasurement.measured_at.asc()))).scalars().all()
    points = [_to_out(r) for r in rows]
    return MetricTrendsOut(
        range=range_param,
        points=points,
        weight_delta_kg=_calc_delta(points, "weight_kg"),
        waist_delta_cm=_calc_delta(points, "waist_cm"),
        chest_delta_cm=_calc_delta(points, "chest_cm"),
        biceps_delta_cm=_calc_delta(points, "biceps_cm"),
    )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.auto_create_tables:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


app = FastAPI(title="Body Metrics Service", version="0.1.0", lifespan=lifespan)
app.add_middleware(CorrelationIdMiddleware)
setup_metrics(app, settings.service_name)
app.include_router(create_health_router(settings.service_name, {"database": check_db_ready}))
app.include_router(router)
