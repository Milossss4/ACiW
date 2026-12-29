from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class BodyMeasurementUpsert(BaseModel):
    measured_at: date
    weight_kg: Decimal | None = Field(default=None, gt=0, le=500)
    chest_cm: Decimal | None = Field(default=None, gt=0, le=300)
    biceps_cm: Decimal | None = Field(default=None, gt=0, le=150)
    waist_cm: Decimal | None = Field(default=None, gt=0, le=300)
    thigh_cm: Decimal | None = Field(default=None, gt=0, le=200)
    calf_cm: Decimal | None = Field(default=None, gt=0, le=150)
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def require_any_metric(self) -> "BodyMeasurementUpsert":
        metrics = [
            self.weight_kg,
            self.chest_cm,
            self.biceps_cm,
            self.waist_cm,
            self.thigh_cm,
            self.calf_cm,
        ]
        if all(m is None for m in metrics):
            raise ValueError("Provide at least one body measurement value")
        return self


class BodyMeasurementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    measured_at: date
    weight_kg: float | None = None
    chest_cm: float | None = None
    biceps_cm: float | None = None
    waist_cm: float | None = None
    thigh_cm: float | None = None
    calf_cm: float | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class MetricTrendsOut(BaseModel):
    range: str
    points: list[BodyMeasurementOut]
    weight_delta_kg: float | None = None
    waist_delta_cm: float | None = None
    chest_delta_cm: float | None = None
    biceps_delta_cm: float | None = None
