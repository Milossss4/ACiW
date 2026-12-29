from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UserProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    email: str | None = None
    display_name: str
    avatar_url: str | None = None
    bio: str | None = None
    followers_count: int
    following_count: int
    is_followed_by_me: bool = False
    created_at: datetime


class UserProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    avatar_url: str | None = Field(default=None, max_length=2048)
    bio: str | None = Field(default=None, max_length=500)


class FollowStatusOut(BaseModel):
    follower_id: UUID
    followee_id: UUID
    following: bool
    followers_count: int
