import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, status
from shared.auth import CurrentUser, get_current_user, get_optional_user
from shared.events import KafkaEventProducer, Topics
from shared.health import create_health_router
from shared.logging import CorrelationIdMiddleware, configure_logging
from shared.metrics import setup_metrics
from shared.pagination import PaginatedResponse
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db.models import Base, Exercise, PlanDay, PlanDayExercise, WorkoutPlan
from app.db.session import AsyncSessionLocal, check_db_ready, engine, get_db
from app.schemas import (
    ExerciseCreate,
    ExerciseOut,
    PlanDayExerciseOut,
    PlanDayOut,
    VisibilityUpdate,
    WorkoutPlanCreate,
    WorkoutPlanOut,
)

configure_logging(settings.service_name, settings.log_level)
logger = logging.getLogger(__name__)

SYSTEM_EXERCISES: list[tuple[str, str, str]] = [
    ("Wyciskanie sztangi na ławce płaskiej", "chest", "barbell"),
    ("Wyciskanie hantli na skosie dodatnim", "chest", "dumbbell"),
    ("Rozpiętki na maszynie (Butterfly)", "chest", "machine"),
    ("Przysiad ze sztangą na plecach", "legs", "barbell"),
    ("Rumuński martwy ciąg (RDL)", "legs", "barbell"),
    ("Wypychanie nóg na suwnicy", "legs", "machine"),
    ("Martwy ciąg klasyczny", "back", "barbell"),
    ("Podciąganie na drążku", "back", "bodyweight"),
    ("Wiosłowanie sztangą w opadzie", "back", "barbell"),
    ("Ściąganie drążka wyciągu górnego", "back", "cable"),
    ("Wyciskanie żołnierskie (OHP)", "shoulders", "barbell"),
    ("Wznosy hantli bokiem", "shoulders", "dumbbell"),
    ("Uginanie ramion ze sztangą", "biceps", "barbell"),
    ("Prostowanie ramion na wyciągu górnym", "triceps", "cable"),
    ("Deska (Plank)", "core", "bodyweight"),
]

kafka_producer = KafkaEventProducer(
    bootstrap_servers=settings.kafka_bootstrap_servers,
    service_name=settings.service_name,
    enabled=settings.kafka_enabled,
)


async def seed_system_exercises() -> None:
    async with AsyncSessionLocal() as db:
        existing_names = set(
            (await db.execute(select(Exercise.name).where(Exercise.is_system.is_(True))))
            .scalars()
            .all()
        )
        added = 0
        for name, muscle_group, equipment in SYSTEM_EXERCISES:
            if name not in existing_names:
                db.add(
                    Exercise(
                        name=name,
                        muscle_group=muscle_group,
                        equipment=equipment,
                        is_system=True,
                        created_by_user_id=None,
                    )
                )
                added += 1
        if added:
            await db.commit()
            logger.info("Seeded %d system exercises", added)


def _serialize_plan(plan: WorkoutPlan) -> WorkoutPlanOut:
    return WorkoutPlanOut(
        id=plan.id,
        author_id=plan.author_id,
        title=plan.title,
        description=plan.description,
        difficulty=plan.difficulty,
        visibility=plan.visibility,
        source_plan_id=plan.source_plan_id,
        clone_count=plan.clone_count,
        version=plan.version,
        published_at=plan.published_at,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
        days=[
            PlanDayOut(
                id=day.id,
                day_order=day.day_order,
                name=day.name,
                notes=day.notes,
                exercises=[
                    PlanDayExerciseOut(
                        id=pe.id,
                        exercise_id=pe.exercise_id,
                        exercise_name=pe.exercise.name if pe.exercise else "Unknown",
                        muscle_group=pe.exercise.muscle_group if pe.exercise else "",
                        exercise_order=pe.exercise_order,
                        target_sets=pe.target_sets,
                        target_reps_min=pe.target_reps_min,
                        target_reps_max=pe.target_reps_max,
                        rest_seconds=pe.rest_seconds,
                        notes=pe.notes,
                    )
                    for pe in day.exercises
                ],
            )
            for day in plan.days
        ],
    )


async def _load_plan(db: AsyncSession, plan_id: UUID) -> WorkoutPlan | None:
    stmt = (
        select(WorkoutPlan)
        .options(
            selectinload(WorkoutPlan.days)
            .selectinload(PlanDay.exercises)
            .selectinload(PlanDayExercise.exercise)
        )
        .where(WorkoutPlan.id == plan_id)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def _emit_plan_event(topic: str, plan: WorkoutPlan, user: CurrentUser) -> None:
    await kafka_producer.publish(
        topic=topic,
        key=str(plan.id),
        payload={
            "plan_id": str(plan.id),
            "author_id": str(plan.author_id),
            "author_username": user.username,
            "author_display_name": user.display_name or user.username,
            "title": plan.title,
            "description": plan.description,
            "difficulty": plan.difficulty,
            "visibility": plan.visibility,
            "version": plan.version,
            "clone_count": plan.clone_count,
            "days_count": len(plan.days),
            "days": [
                {
                    "day_order": d.day_order,
                    "name": d.name,
                    "exercises_count": len(d.exercises),
                }
                for d in plan.days
            ],
        },
    )


exercises_router = APIRouter(prefix="/api/v1/exercises", tags=["Exercises"])
plans_router = APIRouter(prefix="/api/v1/plans", tags=["Workout Plans"])


@exercises_router.get("", response_model=list[ExerciseOut])
async def list_exercises(
    muscle_group: str | None = Query(default=None),
    q: str | None = Query(default=None),
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ExerciseOut]:
    stmt = select(Exercise).where(
        or_(Exercise.is_system.is_(True), Exercise.created_by_user_id == current.id)
    )
    if muscle_group:
        stmt = stmt.where(func.lower(Exercise.muscle_group) == muscle_group.lower())
    if q:
        stmt = stmt.where(func.lower(Exercise.name).like(f"%{q.lower()}%"))
    rows = (await db.execute(stmt.order_by(Exercise.muscle_group, Exercise.name))).scalars().all()
    return [ExerciseOut.model_validate(e) for e in rows]


@exercises_router.post("", response_model=ExerciseOut, status_code=status.HTTP_201_CREATED)
async def create_exercise(
    body: ExerciseCreate,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExerciseOut:
    exercise = Exercise(
        name=body.name.strip(),
        muscle_group=body.muscle_group.lower().strip(),
        equipment=body.equipment.lower().strip() if body.equipment else None,
        description=body.description,
        is_system=False,
        created_by_user_id=current.id,
    )
    db.add(exercise)
    await db.commit()
    await db.refresh(exercise)
    return ExerciseOut.model_validate(exercise)


@exercises_router.delete("/{exercise_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_exercise(
    exercise_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    exercise = await db.get(Exercise, exercise_id)
    if exercise is None or exercise.is_system or exercise.created_by_user_id != current.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exercise not found")
    await db.delete(exercise)
    await db.commit()


@plans_router.get("", response_model=list[WorkoutPlanOut])
async def list_my_plans(
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[WorkoutPlanOut]:
    stmt = (
        select(WorkoutPlan)
        .options(
            selectinload(WorkoutPlan.days)
            .selectinload(PlanDay.exercises)
            .selectinload(PlanDayExercise.exercise)
        )
        .where(WorkoutPlan.author_id == current.id)
        .order_by(WorkoutPlan.updated_at.desc())
    )
    plans = (await db.execute(stmt)).scalars().all()
    return [_serialize_plan(p) for p in plans]


@plans_router.get("/public", response_model=PaginatedResponse[WorkoutPlanOut])
async def list_public_plans(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[WorkoutPlanOut]:
    total = (
        await db.execute(
            select(func.count()).select_from(WorkoutPlan).where(WorkoutPlan.visibility == "PUBLIC")
        )
    ).scalar_one()
    stmt = (
        select(WorkoutPlan)
        .options(
            selectinload(WorkoutPlan.days)
            .selectinload(PlanDay.exercises)
            .selectinload(PlanDayExercise.exercise)
        )
        .where(WorkoutPlan.visibility == "PUBLIC")
        .order_by(WorkoutPlan.published_at.desc(), WorkoutPlan.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    plans = (await db.execute(stmt)).scalars().all()
    return PaginatedResponse(
        items=[_serialize_plan(p) for p in plans],
        total=total,
        limit=limit,
        offset=offset,
    )


@plans_router.post("", response_model=WorkoutPlanOut, status_code=status.HTTP_201_CREATED)
async def create_plan(
    body: WorkoutPlanCreate,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkoutPlanOut:
    now = datetime.now(UTC)
    plan = WorkoutPlan(
        author_id=current.id,
        title=body.title.strip(),
        description=body.description,
        difficulty=body.difficulty,
        visibility=body.visibility,
        published_at=now if body.visibility == "PUBLIC" else None,
    )
    for d in body.days:
        day = PlanDay(day_order=d.day_order, name=d.name.strip(), notes=d.notes)
        for ex in d.exercises:
            day.exercises.append(
                PlanDayExercise(
                    exercise_id=ex.exercise_id,
                    exercise_order=ex.exercise_order,
                    target_sets=ex.target_sets,
                    target_reps_min=ex.target_reps_min,
                    target_reps_max=ex.target_reps_max,
                    rest_seconds=ex.rest_seconds,
                    notes=ex.notes,
                )
            )
        plan.days.append(day)

    db.add(plan)
    await db.commit()
    loaded = await _load_plan(db, plan.id)
    assert loaded is not None
    if loaded.visibility == "PUBLIC":
        await _emit_plan_event(Topics.PLAN_PUBLISHED, loaded, current)
    return _serialize_plan(loaded)


@plans_router.get("/{plan_id}", response_model=WorkoutPlanOut)
async def get_plan(
    plan_id: UUID,
    current: CurrentUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> WorkoutPlanOut:
    plan = await _load_plan(db, plan_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workout plan not found")
    if plan.visibility != "PUBLIC" and (current is None or plan.author_id != current.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Plan is private")
    return _serialize_plan(plan)


@plans_router.put("/{plan_id}", response_model=WorkoutPlanOut)
async def update_plan(
    plan_id: UUID,
    body: WorkoutPlanCreate,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkoutPlanOut:
    plan = await _load_plan(db, plan_id)
    if plan is None or plan.author_id != current.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workout plan not found")

    was_public = plan.visibility == "PUBLIC"
    plan.title = body.title.strip()
    plan.description = body.description
    plan.difficulty = body.difficulty
    plan.visibility = body.visibility
    plan.version += 1
    plan.updated_at = datetime.now(UTC)
    if body.visibility == "PUBLIC" and plan.published_at is None:
        plan.published_at = datetime.now(UTC)

    plan.days.clear()
    await db.flush()

    for d in body.days:
        day = PlanDay(day_order=d.day_order, name=d.name.strip(), notes=d.notes)
        for ex in d.exercises:
            day.exercises.append(
                PlanDayExercise(
                    exercise_id=ex.exercise_id,
                    exercise_order=ex.exercise_order,
                    target_sets=ex.target_sets,
                    target_reps_min=ex.target_reps_min,
                    target_reps_max=ex.target_reps_max,
                    rest_seconds=ex.rest_seconds,
                    notes=ex.notes,
                )
            )
        plan.days.append(day)

    await db.commit()
    loaded = await _load_plan(db, plan.id)
    assert loaded is not None

    if not was_public and loaded.visibility == "PUBLIC":
        await _emit_plan_event(Topics.PLAN_PUBLISHED, loaded, current)
    elif was_public or loaded.visibility == "PUBLIC":
        await _emit_plan_event(Topics.PLAN_UPDATED, loaded, current)

    return _serialize_plan(loaded)


@plans_router.patch("/{plan_id}/visibility", response_model=WorkoutPlanOut)
async def update_visibility(
    plan_id: UUID,
    body: VisibilityUpdate,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkoutPlanOut:
    plan = await _load_plan(db, plan_id)
    if plan is None or plan.author_id != current.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workout plan not found")

    prev = plan.visibility
    plan.visibility = body.visibility
    plan.version += 1
    plan.updated_at = datetime.now(UTC)
    if body.visibility == "PUBLIC" and plan.published_at is None:
        plan.published_at = datetime.now(UTC)
    await db.commit()
    loaded = await _load_plan(db, plan.id)
    assert loaded is not None

    if prev != "PUBLIC" and loaded.visibility == "PUBLIC":
        await _emit_plan_event(Topics.PLAN_PUBLISHED, loaded, current)
    elif prev == "PUBLIC":
        await _emit_plan_event(Topics.PLAN_UPDATED, loaded, current)

    return _serialize_plan(loaded)


@plans_router.delete("/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_plan(
    plan_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    plan = await _load_plan(db, plan_id)
    if plan is None or plan.author_id != current.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workout plan not found")
    was_public = plan.visibility == "PUBLIC"
    if was_public:
        plan.visibility = "PRIVATE"
        plan.version += 1
        await _emit_plan_event(Topics.PLAN_UPDATED, plan, current)
    await db.delete(plan)
    await db.commit()


@plans_router.post("/{plan_id}/clone", response_model=WorkoutPlanOut, status_code=status.HTTP_201_CREATED)
async def clone_plan(
    plan_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkoutPlanOut:
    source = await _load_plan(db, plan_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workout plan not found")
    if source.visibility != "PUBLIC" and source.author_id != current.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot clone private plan")

    cloned = WorkoutPlan(
        author_id=current.id,
        title=f"{source.title} (kopia)",
        description=source.description,
        difficulty=source.difficulty,
        visibility="PRIVATE",
        source_plan_id=source.id,
    )

    # Klonowanie własnych ćwiczeń autora, aby klon był w 100% niezależny
    exercise_map: dict[UUID, UUID] = {}
    for d in source.days:
        new_day = PlanDay(day_order=d.day_order, name=d.name, notes=d.notes)
        for pe in d.exercises:
            target_ex_id = pe.exercise_id
            if pe.exercise and not pe.exercise.is_system and pe.exercise.created_by_user_id != current.id:
                if pe.exercise_id not in exercise_map:
                    copied_ex = Exercise(
                        name=pe.exercise.name,
                        muscle_group=pe.exercise.muscle_group,
                        equipment=pe.exercise.equipment,
                        description=pe.exercise.description,
                        is_system=False,
                        created_by_user_id=current.id,
                    )
                    db.add(copied_ex)
                    await db.flush()
                    exercise_map[pe.exercise_id] = copied_ex.id
                target_ex_id = exercise_map[pe.exercise_id]

            new_day.exercises.append(
                PlanDayExercise(
                    exercise_id=target_ex_id,
                    exercise_order=pe.exercise_order,
                    target_sets=pe.target_sets,
                    target_reps_min=pe.target_reps_min,
                    target_reps_max=pe.target_reps_max,
                    rest_seconds=pe.rest_seconds,
                    notes=pe.notes,
                )
            )
        cloned.days.append(new_day)

    source.clone_count += 1
    db.add(cloned)
    await db.commit()

    await kafka_producer.publish(
        topic=Topics.POST_INTERACTED,
        key=str(source.id),
        payload={
            "interaction_type": "PLAN_CLONED",
            "actor_id": str(current.id),
            "target_owner_id": str(source.author_id),
            "target_id": str(source.id),
            "metadata": {"cloned_plan_id": str(cloned.id), "clone_count": source.clone_count},
        },
    )

    loaded_clone = await _load_plan(db, cloned.id)
    assert loaded_clone is not None
    return _serialize_plan(loaded_clone)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.auto_create_tables:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await seed_system_exercises()
    await kafka_producer.start()
    yield
    await kafka_producer.stop()
    await engine.dispose()


app = FastAPI(title="Workout Plan Service", version="0.1.0", lifespan=lifespan)
app.add_middleware(CorrelationIdMiddleware)
setup_metrics(app, settings.service_name)
app.include_router(create_health_router(settings.service_name, {"database": check_db_ready}))
app.include_router(exercises_router)
app.include_router(plans_router)
