import json
import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, status
from redis.asyncio import Redis
from shared.auth import CurrentUser, get_current_user, get_optional_user
from shared.events import EventEnvelope, KafkaEventConsumer, KafkaEventProducer, Topics
from shared.health import create_health_router
from shared.logging import CorrelationIdMiddleware, configure_logging
from shared.metrics import setup_metrics
from shared.pagination import PaginatedResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import (
    AuthorProfileProjection,
    Base,
    FeedPost,
    FollowEdgeProjection,
    PostComment,
    PostLike,
    ProcessedEvent,
)
from app.db.session import AsyncSessionLocal, check_db_ready, engine, get_db
from app.schemas import AuthorBrief, CommentCreate, CommentOut, FeedPostOut, LikeStatusOut

configure_logging(settings.service_name, settings.log_level)
logger = logging.getLogger(__name__)

valkey_client: Redis | None = None

kafka_producer = KafkaEventProducer(
    bootstrap_servers=settings.kafka_bootstrap_servers,
    service_name=settings.service_name,
    enabled=settings.kafka_enabled,
)


async def _invalidate_public_feed_cache() -> None:
    if valkey_client is None:
        return
    try:
        await valkey_client.incr("feed:public:version")
    except Exception:
        logger.warning("Failed to bump Valkey feed cache version")


async def _upsert_author_projection(
    db: AsyncSession,
    user_id: UUID,
    username: str | None,
    display_name: str | None,
    avatar_url: str | None = None,
) -> AuthorProfileProjection:
    existing = await db.get(AuthorProfileProjection, user_id)
    uname = username or str(user_id)[:8]
    dname = display_name or uname
    if existing is None:
        existing = AuthorProfileProjection(
            user_id=user_id,
            username=uname,
            display_name=dname,
            avatar_url=avatar_url,
        )
        db.add(existing)
    else:
        if username:
            existing.username = username
        if display_name:
            existing.display_name = display_name
        if avatar_url is not None:
            existing.avatar_url = avatar_url
        existing.updated_at = datetime.now(UTC)
    return existing


async def process_kafka_event(db: AsyncSession, topic: str, envelope: EventEnvelope) -> None:
    if await db.get(ProcessedEvent, envelope.event_id) is not None:
        return

    p = envelope.payload

    if topic in (Topics.USER_REGISTERED, Topics.USER_PROFILE_UPDATED):
        await _upsert_author_projection(
            db,
            user_id=UUID(p["user_id"]),
            username=p.get("username"),
            display_name=p.get("display_name"),
            avatar_url=p.get("avatar_url"),
        )

    elif topic == Topics.USER_FOLLOW_CHANGED:
        follower_id = UUID(p["follower_id"])
        followee_id = UUID(p["followee_id"])
        edge = await db.get(FollowEdgeProjection, (follower_id, followee_id))
        if p.get("action") == "FOLLOWED" and edge is None:
            db.add(FollowEdgeProjection(follower_id=follower_id, followee_id=followee_id))
        elif p.get("action") == "UNFOLLOWED" and edge is not None:
            await db.delete(edge)

    elif topic in (Topics.PLAN_PUBLISHED, Topics.PLAN_UPDATED):
        plan_id = UUID(p["plan_id"])
        author_id = UUID(p["author_id"])
        await _upsert_author_projection(
            db,
            user_id=author_id,
            username=p.get("author_username"),
            display_name=p.get("author_display_name"),
        )
        existing = (
            await db.execute(
                select(FeedPost).where(
                    FeedPost.post_type == "WORKOUT_PLAN",
                    FeedPost.source_id == plan_id,
                )
            )
        ).scalar_one_or_none()

        version = int(p.get("version", 1))
        is_visible = p.get("visibility") == "PUBLIC"
        plan_payload = {
            "difficulty": p.get("difficulty"),
            "days_count": p.get("days_count", 0),
            "clone_count": p.get("clone_count", 0),
            "days": p.get("days", []),
        }
        if existing is None:
            if is_visible:
                db.add(
                    FeedPost(
                        post_type="WORKOUT_PLAN",
                        source_id=plan_id,
                        author_id=author_id,
                        title=p["title"],
                        caption=p.get("description"),
                        payload=plan_payload,
                        source_version=version,
                        is_visible=True,
                        published_at=envelope.occurred_at,
                    )
                )
        elif version >= existing.source_version:
            existing.title = p["title"]
            existing.caption = p.get("description")
            existing.payload = plan_payload
            existing.source_version = version
            existing.is_visible = is_visible
            existing.updated_at = datetime.now(UTC)

        await _invalidate_public_feed_cache()

    elif topic == Topics.WORKOUT_COMPLETED:
        if p.get("is_public"):
            session_id = UUID(p["session_id"])
            author_id = UUID(p["user_id"])
            await _upsert_author_projection(
                db,
                user_id=author_id,
                username=p.get("author_username"),
                display_name=p.get("author_display_name"),
            )
            existing = (
                await db.execute(
                    select(FeedPost).where(
                        FeedPost.post_type == "WORKOUT_SESSION",
                        FeedPost.source_id == session_id,
                    )
                )
            ).scalar_one_or_none()
            if existing is None:
                db.add(
                    FeedPost(
                        post_type="WORKOUT_SESSION",
                        source_id=session_id,
                        author_id=author_id,
                        title=p["title"],
                        caption=p.get("notes"),
                        payload={
                            "duration_seconds": p.get("duration_seconds", 0),
                            "total_volume_kg": p.get("total_volume_kg", 0),
                            "total_sets": p.get("total_sets", 0),
                            "pr_count": p.get("pr_count", 0),
                            "prs": p.get("prs", []),
                            "exercises": p.get("exercises", []),
                        },
                        is_visible=True,
                        published_at=envelope.occurred_at,
                    )
                )
                await _invalidate_public_feed_cache()

    elif topic == Topics.POST_INTERACTED and p.get("interaction_type") == "PLAN_CLONED":
        plan_id = UUID(p["target_id"])
        post = (
            await db.execute(
                select(FeedPost).where(
                    FeedPost.post_type == "WORKOUT_PLAN",
                    FeedPost.source_id == plan_id,
                )
            )
        ).scalar_one_or_none()
        if post is not None:
            updated_payload = dict(post.payload)
            meta_count = p.get("metadata", {}).get("clone_count")
            updated_payload["clone_count"] = (
                meta_count if meta_count is not None else updated_payload.get("clone_count", 0) + 1
            )
            post.payload = updated_payload
            await _invalidate_public_feed_cache()

    db.add(ProcessedEvent(event_id=envelope.event_id, topic=topic))
    await db.commit()


async def _handle_kafka_event(topic: str, envelope: EventEnvelope) -> None:
    async with AsyncSessionLocal() as db:
        await process_kafka_event(db, topic, envelope)


kafka_consumer = KafkaEventConsumer(
    bootstrap_servers=settings.kafka_bootstrap_servers,
    topics=[
        Topics.USER_REGISTERED,
        Topics.USER_PROFILE_UPDATED,
        Topics.USER_FOLLOW_CHANGED,
        Topics.PLAN_PUBLISHED,
        Topics.PLAN_UPDATED,
        Topics.WORKOUT_COMPLETED,
        Topics.POST_INTERACTED,
    ],
    group_id="social-feed-service-group",
    handler=_handle_kafka_event,
    enabled=settings.kafka_enabled,
)


async def _authors_map(db: AsyncSession, user_ids: set[UUID]) -> dict[UUID, AuthorBrief]:
    if not user_ids:
        return {}
    rows = (
        await db.execute(
            select(AuthorProfileProjection).where(AuthorProfileProjection.user_id.in_(user_ids))
        )
    ).scalars().all()
    result = {
        r.user_id: AuthorBrief(
            user_id=r.user_id,
            username=r.username,
            display_name=r.display_name,
            avatar_url=r.avatar_url,
        )
        for r in rows
    }
    for uid in user_ids:
        if uid not in result:
            result[uid] = AuthorBrief(
                user_id=uid, username=str(uid)[:8], display_name=f"User {str(uid)[:6]}"
            )
    return result


router = APIRouter(prefix="/api/v1/feed", tags=["Social Feed"])


@router.get("", response_model=PaginatedResponse[FeedPostOut])
async def get_feed(
    scope: Literal["all", "following"] = Query(default="all"),
    post_type: Literal["all", "plan", "workout"] = Query(default="all", alias="type"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: CurrentUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[FeedPostOut]:
    if scope == "following" and current is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required for following feed",
        )

    cache_key: str | None = None
    if scope == "all" and current is None and valkey_client is not None:
        try:
            ver = await valkey_client.get("feed:public:version") or "0"
            cache_key = f"feed:public:{post_type}:v{ver}:{limit}:{offset}"
            cached = await valkey_client.get(cache_key)
            if cached:
                return PaginatedResponse[FeedPostOut].model_validate_json(cached)
        except Exception:
            cache_key = None

    stmt = select(FeedPost).where(FeedPost.is_visible.is_(True))
    count_stmt = select(func.count()).select_from(FeedPost).where(FeedPost.is_visible.is_(True))

    if post_type == "plan":
        stmt = stmt.where(FeedPost.post_type == "WORKOUT_PLAN")
        count_stmt = count_stmt.where(FeedPost.post_type == "WORKOUT_PLAN")
    elif post_type == "workout":
        stmt = stmt.where(FeedPost.post_type == "WORKOUT_SESSION")
        count_stmt = count_stmt.where(FeedPost.post_type == "WORKOUT_SESSION")

    if scope == "following" and current is not None:
        followed_subq = select(FollowEdgeProjection.followee_id).where(
            FollowEdgeProjection.follower_id == current.id
        )
        stmt = stmt.where(FeedPost.author_id.in_(followed_subq))
        count_stmt = count_stmt.where(FeedPost.author_id.in_(followed_subq))

    total = (await db.execute(count_stmt)).scalar_one()
    posts = (
        await db.execute(
            stmt.order_by(FeedPost.published_at.desc(), FeedPost.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()

    authors = await _authors_map(db, {p.author_id for p in posts})
    liked_ids: set[UUID] = set()
    if current and posts:
        liked_ids = set(
            (
                await db.execute(
                    select(PostLike.post_id).where(
                        PostLike.user_id == current.id,
                        PostLike.post_id.in_([p.id for p in posts]),
                    )
                )
            )
            .scalars()
            .all()
        )

    response = PaginatedResponse(
        items=[
            FeedPostOut(
                id=p.id,
                post_type=p.post_type,
                source_id=p.source_id,
                author=authors[p.author_id],
                title=p.title,
                caption=p.caption,
                payload=p.payload,
                likes_count=p.likes_count,
                comments_count=p.comments_count,
                is_liked_by_me=p.id in liked_ids,
                published_at=p.published_at,
            )
            for p in posts
        ],
        total=total,
        limit=limit,
        offset=offset,
    )

    if cache_key and valkey_client is not None:
        try:
            await valkey_client.set(
                cache_key,
                json.dumps(response.model_dump(mode="json")),
                ex=settings.feed_cache_ttl_seconds,
            )
        except Exception:
            pass

    return response


@router.get("/posts/{post_id}", response_model=FeedPostOut)
async def get_post(
    post_id: UUID,
    current: CurrentUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> FeedPostOut:
    post = await db.get(FeedPost, post_id)
    if post is None or not post.is_visible:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    authors = await _authors_map(db, {post.author_id})
    liked = False
    if current:
        liked = (await db.get(PostLike, (post.id, current.id))) is not None
    return FeedPostOut(
        id=post.id,
        post_type=post.post_type,
        source_id=post.source_id,
        author=authors[post.author_id],
        title=post.title,
        caption=post.caption,
        payload=post.payload,
        likes_count=post.likes_count,
        comments_count=post.comments_count,
        is_liked_by_me=liked,
        published_at=post.published_at,
    )


@router.post("/posts/{post_id}/like", response_model=LikeStatusOut)
async def like_post(
    post_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LikeStatusOut:
    post = await db.get(FeedPost, post_id)
    if post is None or not post.is_visible:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")

    existing = await db.get(PostLike, (post.id, current.id))
    if existing is None:
        db.add(PostLike(post_id=post.id, user_id=current.id))
        post.likes_count += 1
        await db.commit()
        await _invalidate_public_feed_cache()
        await kafka_producer.publish(
            topic=Topics.POST_INTERACTED,
            key=str(post.id),
            payload={
                "interaction_type": "POST_LIKED",
                "actor_id": str(current.id),
                "target_owner_id": str(post.author_id),
                "target_id": str(post.id),
                "metadata": {"post_type": post.post_type},
            },
        )
    return LikeStatusOut(post_id=post.id, liked=True, likes_count=post.likes_count)


@router.delete("/posts/{post_id}/like", response_model=LikeStatusOut)
async def unlike_post(
    post_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LikeStatusOut:
    post = await db.get(FeedPost, post_id)
    if post is None or not post.is_visible:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")

    existing = await db.get(PostLike, (post.id, current.id))
    if existing is not None:
        await db.delete(existing)
        post.likes_count = max(0, post.likes_count - 1)
        await db.commit()
        await _invalidate_public_feed_cache()
    return LikeStatusOut(post_id=post.id, liked=False, likes_count=post.likes_count)


@router.get("/posts/{post_id}/comments", response_model=list[CommentOut])
async def list_comments(
    post_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> list[CommentOut]:
    rows = (
        await db.execute(
            select(PostComment)
            .where(PostComment.post_id == post_id)
            .order_by(PostComment.created_at.asc())
        )
    ).scalars().all()
    authors = await _authors_map(db, {c.author_id for c in rows})
    return [
        CommentOut(
            id=c.id,
            post_id=c.post_id,
            author=authors[c.author_id],
            content=c.content,
            created_at=c.created_at,
        )
        for c in rows
    ]


@router.post("/posts/{post_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
async def create_comment(
    post_id: UUID,
    body: CommentCreate,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CommentOut:
    post = await db.get(FeedPost, post_id)
    if post is None or not post.is_visible:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")

    author = await _upsert_author_projection(
        db,
        user_id=current.id,
        username=current.username,
        display_name=current.display_name or current.username,
    )
    comment = PostComment(post_id=post.id, author_id=current.id, content=body.content.strip())
    db.add(comment)
    post.comments_count += 1
    await db.commit()
    await db.refresh(comment)
    await _invalidate_public_feed_cache()

    await kafka_producer.publish(
        topic=Topics.POST_INTERACTED,
        key=str(post.id),
        payload={
            "interaction_type": "POST_COMMENTED",
            "actor_id": str(current.id),
            "target_owner_id": str(post.author_id),
            "target_id": str(post.id),
            "metadata": {"comment_id": str(comment.id)},
        },
    )
    return CommentOut(
        id=comment.id,
        post_id=comment.post_id,
        author=AuthorBrief(
            user_id=author.user_id,
            username=author.username,
            display_name=author.display_name,
            avatar_url=author.avatar_url,
        ),
        content=comment.content,
        created_at=comment.created_at,
    )


@router.delete("/posts/{post_id}/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    post_id: UUID,
    comment_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    comment = await db.get(PostComment, comment_id)
    if comment is None or comment.post_id != post_id or comment.author_id != current.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
    post = await db.get(FeedPost, post_id)
    if post is not None:
        post.comments_count = max(0, post.comments_count - 1)
    await db.delete(comment)
    await db.commit()
    await _invalidate_public_feed_cache()


async def _check_valkey() -> bool:
    if valkey_client is None:
        return True
    try:
        return bool(await valkey_client.ping())
    except Exception:
        return False


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global valkey_client
    if settings.auto_create_tables:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    try:
        valkey_client = Redis.from_url(settings.valkey_url, decode_responses=True)
        await valkey_client.ping()
    except Exception:
        logger.warning("Valkey unavailable; running feed without cache")
        valkey_client = None

    await kafka_producer.start()
    await kafka_consumer.start()
    yield
    await kafka_consumer.stop()
    await kafka_producer.stop()
    if valkey_client is not None:
        await valkey_client.aclose()
    await engine.dispose()


app = FastAPI(title="Social & Feed Service", version="0.1.0", lifespan=lifespan)
app.add_middleware(CorrelationIdMiddleware)
setup_metrics(app, settings.service_name)
app.include_router(
    create_health_router(
        settings.service_name,
        {"database": check_db_ready, "valkey": _check_valkey},
    )
)
app.include_router(router)
