import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, status
from shared.auth import CurrentUser, get_current_user
from shared.events import KafkaEventProducer, Topics
from shared.health import create_health_router
from shared.logging import CorrelationIdMiddleware, configure_logging
from shared.metrics import setup_metrics
from shared.pagination import PaginatedResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db.models import Base, PersonalRecord, SessionExercise, WorkoutSession, WorkoutSet
from app.db.session import check_db_ready, engine, get_db
from app.schemas import (
    CompleteSessionRequest,
    ExerciseHistoryEntry,
    PersonalRecordOut,
    SessionCreate,
    SessionExerciseCreate,
    SessionExerciseOut,
    SetCreate,
    WorkoutSessionOut,
    WorkoutSetOut,
)

configure_logging(settings.service_name, settings.log_level)
logger = logging.getLogger(__name__)

kafka_producer = KafkaEventProducer(
    bootstrap_servers=settings.kafka_bootstrap_servers,
    service_name=settings.service_name,
    enabled=settings.kafka_enabled,
)


def _serialize_session(
    session: WorkoutSession, new_prs: list[PersonalRecord] | None = None
) -> WorkoutSessionOut:
    return WorkoutSessionOut(
        id=session.id,
        user_id=session.user_id,
        plan_id=session.plan_id,
        plan_day_id=session.plan_day_id,
        title=session.title,
        status=session.status,
        started_at=session.started_at,
        completed_at=session.completed_at,
        duration_seconds=session.duration_seconds,
        total_volume_kg=float(session.total_volume_kg),
        total_sets=session.total_sets,
        pr_count=session.pr_count,
        is_public=session.is_public,
        notes=session.notes,
        exercises=[
            SessionExerciseOut(
                id=se.id,
                exercise_id=se.exercise_id,
                exercise_name=se.exercise_name_snapshot,
                muscle_group=se.muscle_group_snapshot,
                exercise_order=se.exercise_order,
                notes=se.notes,
                sets=[
                    WorkoutSetOut(
                        id=s.id,
                        set_number=s.set_number,
                        set_type=s.set_type,
                        reps=s.reps,
                        weight_kg=float(s.weight_kg),
                        rpe=float(s.rpe) if s.rpe is not None else None,
                        is_completed=s.is_completed,
                        is_pr=s.is_pr,
                        notes=s.notes,
                        logged_at=s.logged_at,
                    )
                    for s in se.sets
                ],
            )
            for se in session.exercises
        ],
        new_prs=[PersonalRecordOut.model_validate(pr) for pr in (new_prs or [])],
    )


async def _load_session(db: AsyncSession, session_id: UUID) -> WorkoutSession | None:
    stmt = (
        select(WorkoutSession)
        .options(selectinload(WorkoutSession.exercises).selectinload(SessionExercise.sets))
        .where(WorkoutSession.id == session_id)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


router = APIRouter(prefix="/api/v1/workouts", tags=["Training Log"])


@router.post("/sessions", response_model=WorkoutSessionOut, status_code=status.HTTP_201_CREATED)
async def start_session(
    body: SessionCreate,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkoutSessionOut:
    existing_active = (
        await db.execute(
            select(WorkoutSession).where(
                WorkoutSession.user_id == current.id,
                WorkoutSession.status == "IN_PROGRESS",
            )
        )
    ).scalar_one_or_none()
    if existing_active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have an active workout session in progress",
        )

    session = WorkoutSession(
        user_id=current.id,
        plan_id=body.plan_id,
        plan_day_id=body.plan_day_id,
        title=body.title.strip(),
        notes=body.notes,
    )
    for idx, ex in enumerate(body.exercises, start=1):
        session.exercises.append(
            SessionExercise(
                exercise_id=ex.exercise_id,
                exercise_name_snapshot=ex.exercise_name.strip(),
                muscle_group_snapshot=ex.muscle_group,
                exercise_order=ex.exercise_order or idx,
                notes=ex.notes,
            )
        )

    db.add(session)
    await db.commit()
    loaded = await _load_session(db, session.id)
    assert loaded is not None
    return _serialize_session(loaded)


@router.get("/sessions/active", response_model=WorkoutSessionOut | None)
async def get_active_session(
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkoutSessionOut | None:
    stmt = (
        select(WorkoutSession)
        .options(selectinload(WorkoutSession.exercises).selectinload(SessionExercise.sets))
        .where(
            WorkoutSession.user_id == current.id,
            WorkoutSession.status == "IN_PROGRESS",
        )
    )
    session = (await db.execute(stmt)).scalar_one_or_none()
    return _serialize_session(session) if session else None


@router.get("/sessions", response_model=PaginatedResponse[WorkoutSessionOut])
async def list_sessions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[WorkoutSessionOut]:
    total = (
        await db.execute(
            select(func.count())
            .select_from(WorkoutSession)
            .where(WorkoutSession.user_id == current.id, WorkoutSession.status == "COMPLETED")
        )
    ).scalar_one()
    stmt = (
        select(WorkoutSession)
        .options(selectinload(WorkoutSession.exercises).selectinload(SessionExercise.sets))
        .where(WorkoutSession.user_id == current.id, WorkoutSession.status == "COMPLETED")
        .order_by(WorkoutSession.completed_at.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.execute(stmt)).scalars().all()
    return PaginatedResponse(
        items=[_serialize_session(s) for s in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/sessions/{session_id}", response_model=WorkoutSessionOut)
async def get_session(
    session_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkoutSessionOut:
    session = await _load_session(db, session_id)
    if session is None or session.user_id != current.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return _serialize_session(session)


@router.post(
    "/sessions/{session_id}/exercises",
    response_model=SessionExerciseOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_session_exercise(
    session_id: UUID,
    body: SessionExerciseCreate,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SessionExerciseOut:
    session = await _load_session(db, session_id)
    if session is None or session.user_id != current.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if session.status != "IN_PROGRESS":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Session is not active")

    next_order = (
        body.exercise_order
        if body.exercise_order is not None
        else (max((e.exercise_order for e in session.exercises), default=0) + 1)
    )
    se = SessionExercise(
        session_id=session.id,
        exercise_id=body.exercise_id,
        exercise_name_snapshot=body.exercise_name.strip(),
        muscle_group_snapshot=body.muscle_group,
        exercise_order=next_order,
        notes=body.notes,
    )
    db.add(se)
    await db.commit()
    await db.refresh(se)
    return SessionExerciseOut(
        id=se.id,
        exercise_id=se.exercise_id,
        exercise_name=se.exercise_name_snapshot,
        muscle_group=se.muscle_group_snapshot,
        exercise_order=se.exercise_order,
        notes=se.notes,
        sets=[],
    )


@router.post(
    "/sessions/{session_id}/exercises/{session_exercise_id}/sets",
    response_model=WorkoutSetOut,
    status_code=status.HTTP_201_CREATED,
)
async def log_set(
    session_id: UUID,
    session_exercise_id: UUID,
    body: SetCreate,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkoutSetOut:
    session = await _load_session(db, session_id)
    if session is None or session.user_id != current.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if session.status != "IN_PROGRESS":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Session is not active")

    se = next((e for e in session.exercises if e.id == session_exercise_id), None)
    if se is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exercise not in session")

    next_num = max((s.set_number for s in se.sets), default=0) + 1
    wset = WorkoutSet(
        session_exercise_id=se.id,
        set_number=next_num,
        set_type=body.set_type,
        reps=body.reps,
        weight_kg=body.weight_kg,
        rpe=body.rpe,
        notes=body.notes,
    )
    db.add(wset)
    await db.commit()
    await db.refresh(wset)
    return WorkoutSetOut(
        id=wset.id,
        set_number=wset.set_number,
        set_type=wset.set_type,
        reps=wset.reps,
        weight_kg=float(wset.weight_kg),
        rpe=float(wset.rpe) if wset.rpe is not None else None,
        is_completed=wset.is_completed,
        is_pr=wset.is_pr,
        notes=wset.notes,
        logged_at=wset.logged_at,
    )


@router.delete("/sessions/{session_id}/sets/{set_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_set(
    session_id: UUID,
    set_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    session = await _load_session(db, session_id)
    if session is None or session.user_id != current.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if session.status != "IN_PROGRESS":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Session is not active")

    target = await db.get(WorkoutSet, set_id)
    if target is None or target.session_exercise_id not in {e.id for e in session.exercises}:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Set not found")
    await db.delete(target)
    await db.commit()


@router.post("/sessions/{session_id}/complete", response_model=WorkoutSessionOut)
async def complete_session(
    session_id: UUID,
    body: CompleteSessionRequest,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkoutSessionOut:
    session = await _load_session(db, session_id)
    if session is None or session.user_id != current.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if session.status != "IN_PROGRESS":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Session already finished")

    now = datetime.now(UTC)
    started = session.started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=UTC)

    total_volume = Decimal("0.00")
    total_sets = 0
    new_prs: list[PersonalRecord] = []

    # Pobierz aktualne rekordy użytkownika dla ćwiczeń w tej sesji
    exercise_ids = list({e.exercise_id for e in session.exercises})
    current_prs_map: dict[tuple[UUID, str], PersonalRecord] = {}
    if exercise_ids:
        existing_prs = (
            await db.execute(
                select(PersonalRecord).where(
                    PersonalRecord.user_id == current.id,
                    PersonalRecord.exercise_id.in_(exercise_ids),
                    PersonalRecord.is_current.is_(True),
                )
            )
        ).scalars().all()
        for pr in existing_prs:
            current_prs_map[(pr.exercise_id, pr.record_type)] = pr

    for se in session.exercises:
        for wset in se.sets:
            if not wset.is_completed or wset.set_type == "WARMUP":
                continue
            total_sets += 1
            set_volume = (wset.weight_kg * Decimal(wset.reps)).quantize(Decimal("0.01"))
            total_volume += set_volume

            if wset.reps <= 0 or wset.weight_kg <= 0:
                continue

            est_1rm = (wset.weight_kg * (Decimal("1") + Decimal(wset.reps) / Decimal("30"))).quantize(
                Decimal("0.01")
            )
            candidates = [
                ("MAX_WEIGHT", wset.weight_kg),
                ("ESTIMATED_1RM", est_1rm),
                ("MAX_SET_VOLUME", set_volume),
            ]
            for rec_type, val in candidates:
                key = (se.exercise_id, rec_type)
                prev_pr = current_prs_map.get(key)
                if prev_pr is None or val > prev_pr.value:
                    if prev_pr is not None:
                        prev_pr.is_current = False
                    new_pr = PersonalRecord(
                        user_id=current.id,
                        exercise_id=se.exercise_id,
                        exercise_name_snapshot=se.exercise_name_snapshot,
                        record_type=rec_type,
                        value=val,
                        weight_kg=wset.weight_kg,
                        reps=wset.reps,
                        workout_set_id=wset.id,
                        session_id=session.id,
                        achieved_at=now,
                        is_current=True,
                    )
                    db.add(new_pr)
                    current_prs_map[key] = new_pr
                    wset.is_pr = True
                    new_prs.append(new_pr)

    session.status = "COMPLETED"
    session.completed_at = now
    session.duration_seconds = max(1, int((now - started).total_seconds()))
    session.total_volume_kg = total_volume
    session.total_sets = total_sets
    session.pr_count = len(new_prs)
    session.is_public = body.is_public
    if body.notes is not None:
        session.notes = body.notes
    session.updated_at = now

    await db.commit()
    loaded = await _load_session(db, session.id)
    assert loaded is not None

    await kafka_producer.publish(
        topic=Topics.WORKOUT_COMPLETED,
        key=str(loaded.id),
        payload={
            "session_id": str(loaded.id),
            "user_id": str(loaded.user_id),
            "author_username": current.username,
            "author_display_name": current.display_name or current.username,
            "title": loaded.title,
            "notes": loaded.notes,
            "is_public": loaded.is_public,
            "duration_seconds": loaded.duration_seconds or 0,
            "total_volume_kg": float(loaded.total_volume_kg),
            "total_sets": loaded.total_sets,
            "pr_count": loaded.pr_count,
            "prs": [
                {
                    "exercise_name": pr.exercise_name_snapshot,
                    "record_type": pr.record_type,
                    "weight_kg": float(pr.weight_kg),
                    "reps": pr.reps,
                    "value": float(pr.value),
                }
                for pr in new_prs
            ],
            "exercises": [
                {
                    "exercise_name": se.exercise_name_snapshot,
                    "sets": [
                        {
                            "reps": s.reps,
                            "weight_kg": float(s.weight_kg),
                            "is_pr": s.is_pr,
                        }
                        for s in se.sets
                        if s.set_type != "WARMUP"
                    ],
                }
                for se in loaded.exercises
            ],
        },
    )
    return _serialize_session(loaded, new_prs=new_prs)


@router.post("/sessions/{session_id}/cancel", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_session(
    session_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    session = await db.get(WorkoutSession, session_id)
    if session is None or session.user_id != current.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if session.status != "IN_PROGRESS":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Session is not active")
    session.status = "CANCELLED"
    session.updated_at = datetime.now(UTC)
    await db.commit()


@router.get("/exercises/{exercise_id}/history", response_model=list[ExerciseHistoryEntry])
async def get_exercise_history(
    exercise_id: UUID,
    limit: int = Query(default=10, ge=1, le=50),
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ExerciseHistoryEntry]:
    stmt = (
        select(SessionExercise)
        .join(WorkoutSession, WorkoutSession.id == SessionExercise.session_id)
        .options(selectinload(SessionExercise.sets), selectinload(SessionExercise.session))
        .where(
            SessionExercise.exercise_id == exercise_id,
            WorkoutSession.user_id == current.id,
            WorkoutSession.status == "COMPLETED",
        )
        .order_by(WorkoutSession.completed_at.desc())
        .limit(limit)
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [
        ExerciseHistoryEntry(
            session_id=se.session_id,
            session_title=se.session.title,
            completed_at=se.session.completed_at or se.session.started_at,
            sets=[
                WorkoutSetOut(
                    id=s.id,
                    set_number=s.set_number,
                    set_type=s.set_type,
                    reps=s.reps,
                    weight_kg=float(s.weight_kg),
                    rpe=float(s.rpe) if s.rpe is not None else None,
                    is_completed=s.is_completed,
                    is_pr=s.is_pr,
                    notes=s.notes,
                    logged_at=s.logged_at,
                )
                for s in se.sets
            ],
        )
        for se in rows
    ]


@router.get("/prs", response_model=list[PersonalRecordOut])
async def list_personal_records(
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[PersonalRecordOut]:
    rows = (
        await db.execute(
            select(PersonalRecord)
            .where(PersonalRecord.user_id == current.id, PersonalRecord.is_current.is_(True))
            .order_by(PersonalRecord.achieved_at.desc())
        )
    ).scalars().all()
    return [PersonalRecordOut.model_validate(pr) for pr in rows]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.auto_create_tables:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    await kafka_producer.start()
    yield
    await kafka_producer.stop()
    await engine.dispose()


app = FastAPI(title="Training Log Service", version="0.1.0", lifespan=lifespan)
app.add_middleware(CorrelationIdMiddleware)
setup_metrics(app, settings.service_name)
app.include_router(create_health_router(settings.service_name, {"database": check_db_ready}))
app.include_router(router)
