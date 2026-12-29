from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ExerciseCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    muscle_group: str = Field(min_length=2, max_length=50)
    equipment: str | None = Field(default=None, max_length=50)
    description: str | None = Field(default=None, max_length=1000)


class ExerciseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    muscle_group: str
    equipment: str | None = None
    description: str | None = None
    is_system: bool
    created_by_user_id: UUID | None = None
    created_at: datetime


class PlanDayExerciseIn(BaseModel):
    exercise_id: UUID
    exercise_order: int = Field(ge=1)
    target_sets: int = Field(ge=1, le=30)
    target_reps_min: int = Field(ge=1, le=200)
    target_reps_max: int = Field(ge=1, le=200)
    rest_seconds: int | None = Field(default=90, ge=0, le=900)
    notes: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def validate_reps(self) -> "PlanDayExerciseIn":
        if self.target_reps_max < self.target_reps_min:
            raise ValueError("target_reps_max must be >= target_reps_min")
        return self


class PlanDayExerciseOut(BaseModel):
    id: UUID
    exercise_id: UUID
    exercise_name: str
    muscle_group: str
    exercise_order: int
    target_sets: int
    target_reps_min: int
    target_reps_max: int
    rest_seconds: int | None = None
    notes: str | None = None


class PlanDayIn(BaseModel):
    day_order: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=100)
    notes: str | None = None
    exercises: list[PlanDayExerciseIn] = Field(default_factory=list)


class PlanDayOut(BaseModel):
    id: UUID
    day_order: int
    name: str
    notes: str | None = None
    exercises: list[PlanDayExerciseOut]


class WorkoutPlanCreate(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    description: str | None = None
    difficulty: Literal["beginner", "intermediate", "advanced"] | None = None
    visibility: Literal["PRIVATE", "PUBLIC"] = "PRIVATE"
    days: list[PlanDayIn] = Field(min_length=1)


class VisibilityUpdate(BaseModel):
    visibility: Literal["PRIVATE", "PUBLIC"]


class WorkoutPlanOut(BaseModel):
    id: UUID
    author_id: UUID
    title: str
    description: str | None = None
    difficulty: str | None = None
    visibility: str
    source_plan_id: UUID | None = None
    clone_count: int
    version: int
    published_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    days: list[PlanDayOut]
