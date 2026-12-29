from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class AuthorBrief(BaseModel):
    user_id: UUID
    username: str
    display_name: str
    avatar_url: str | None = None


class FeedPostOut(BaseModel):
    id: UUID
    post_type: str
    source_id: UUID
    author: AuthorBrief
    title: str
    caption: str | None = None
    payload: dict[str, Any]
    likes_count: int
    comments_count: int
    is_liked_by_me: bool = False
    published_at: datetime


class LikeStatusOut(BaseModel):
    post_id: UUID
    liked: bool
    likes_count: int


class CommentCreate(BaseModel):
    content: str = Field(min_length=1, max_length=1000)


class CommentOut(BaseModel):
    id: UUID
    post_id: UUID
    author: AuthorBrief
    content: str
    created_at: datetime
