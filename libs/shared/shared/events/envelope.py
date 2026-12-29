from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class Topics:
    USER_REGISTERED = "user.registered"
    USER_PROFILE_UPDATED = "user.profile-updated"
    USER_FOLLOW_CHANGED = "user.follow-changed"
    PLAN_PUBLISHED = "plan.published"
    PLAN_UPDATED = "plan.updated"
    WORKOUT_COMPLETED = "workout.completed"
    POST_INTERACTED = "post.interacted"


class EventEnvelope(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    event_type: str
    event_version: int = 1
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    producer: str
    correlation_id: str | None = None
    payload: dict[str, Any]
