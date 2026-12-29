from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SessionExerciseCreate(BaseModel):
    exercise_id: UUID
    exercise_name: str = Field(min_length=1, max_length=120)
    muscle_group: str | None = Field(default=None, max_length=50)
    exercise_order: int | None = Field(default=None, ge=1)
    notes: str | None = None


class SessionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    plan_id: UUID | None = None
    plan_day_id: UUID | None = None
    notes: str | None = None
    exercises: list[SessionExerciseCreate] = Field(default_factory=list)


class SetCreate(BaseModel):
    reps: int = Field(ge=0, le=500)
    weight_kg: Decimal = Field(ge=0, le=1000)
    set_type: Literal["WARMUP", "WORKING", "DROPSET", "FAILURE"] = "WORKING"
    rpe: Decimal | None = Field(default=None, ge=1, le=10)
    notes: str | None = Field(default=None, max_length=300)


class CompleteSessionRequest(BaseModel):
    is_public: bool = False
    notes: str | None = None


class WorkoutSetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    set_number: int
    set_type: str
    reps: int
    weight_kg: float
    rpe: float | None = None
    is_completed: bool
    is_pr: bool
    notes: str | None = None
    logged_at: datetime


class SessionExerciseOut(BaseModel):
    id: UUID
    exercise_id: UUID
    exercise_name: str
    muscle_group: str | None = None
    exercise_order: int
    notes: str | None = None
    sets: list[WorkoutSetOut]


class PersonalRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    exercise_id: UUID
    exercise_name_snapshot: str
    record_type: str
    value: float
    weight_kg: float
    reps: int
    session_id: UUID
    achieved_at: datetime


class WorkoutSessionOut(BaseModel):
    id: UUID
    user_id: UUID
    plan_id: UUID | None = None
    plan_day_id: UUID | None = None
    title: str
    status: str
    started_at: datetime
    completed_at: datetime | None = None
    duration_seconds: int | None = None
    total_volume_kg: float
    total_sets: int
    pr_count: int
    is_public: bool
    notes: str | None = None
    exercises: list[SessionExerciseOut]
    new_prs: list[PersonalRecordOut] = Field(default_factory=list)


class ExerciseHistoryEntry(BaseModel):
    session_id: UUID
    session_title: str
    completed_at: datetime
    sets: list[WorkoutSetOut]
