import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, status
from shared.auth import CurrentUser, get_current_user, get_optional_user
from shared.events import EventEnvelope, KafkaEventConsumer, KafkaEventProducer, Topics
from shared.health import create_health_router
from shared.logging import CorrelationIdMiddleware, configure_logging
from shared.metrics import setup_metrics
from shared.pagination import PaginatedResponse
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Base, ProcessedEvent, User, UserFollow
from app.db.session import AsyncSessionLocal, check_db_ready, engine, get_db
from app.schemas import FollowStatusOut, UserProfileOut, UserProfileUpdate

configure_logging(settings.service_name, settings.log_level)
logger = logging.getLogger(__name__)

kafka_producer = KafkaEventProducer(
    bootstrap_servers=settings.kafka_bootstrap_servers,
    service_name=settings.service_name,
    enabled=settings.kafka_enabled,
)


async def _ensure_user_exists(db: AsyncSession, current: CurrentUser) -> User:
    user = await db.get(User, current.id)
    if user is None:
        user = User(
            id=current.id,
            username=current.username,
            email=current.email or f"{current.username}@local.invalid",
            display_name=current.display_name or current.username,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        await kafka_producer.publish(
            topic=Topics.USER_PROFILE_UPDATED,
            key=str(user.id),
            payload={
                "user_id": str(user.id),
                "username": user.username,
                "display_name": user.display_name,
                "avatar_url": user.avatar_url,
            },
        )
    return user


async def _handle_kafka_event(topic: str, envelope: EventEnvelope) -> None:
    if topic != Topics.USER_REGISTERED:
        return
    async with AsyncSessionLocal() as db:
        if await db.get(ProcessedEvent, envelope.event_id) is not None:
            return
        payload = envelope.payload
        user_id = UUID(payload["user_id"])
        existing = await db.get(User, user_id)
        if existing is None:
            db.add(
                User(
                    id=user_id,
                    username=payload["username"],
                    email=payload["email"],
                    display_name=payload["display_name"],
                    avatar_url=payload.get("avatar_url"),
                )
            )
        db.add(ProcessedEvent(event_id=envelope.event_id, topic=topic))
        await db.commit()
        logger.info("Synced user profile from %s: %s", topic, user_id)


kafka_consumer = KafkaEventConsumer(
    bootstrap_servers=settings.kafka_bootstrap_servers,
    topics=[Topics.USER_REGISTERED],
    group_id="user-service-group",
    handler=_handle_kafka_event,
    enabled=settings.kafka_enabled,
)

router = APIRouter(prefix="/api/v1/users", tags=["Users"])


@router.get("/me", response_model=UserProfileOut)
async def get_my_profile(
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileOut:
    user = await _ensure_user_exists(db, current)
    return UserProfileOut.model_validate(user)


@router.patch("/me", response_model=UserProfileOut)
async def update_my_profile(
    body: UserProfileUpdate,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileOut:
    user = await _ensure_user_exists(db, current)
    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(user, field, value)
    user.updated_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(user)

    await kafka_producer.publish(
        topic=Topics.USER_PROFILE_UPDATED,
        key=str(user.id),
        payload={
            "user_id": str(user.id),
            "username": user.username,
            "display_name": user.display_name,
            "avatar_url": user.avatar_url,
        },
    )
    return UserProfileOut.model_validate(user)


@router.get("", response_model=PaginatedResponse[UserProfileOut])
async def search_users(
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: CurrentUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[UserProfileOut]:
    stmt = select(User)
    count_stmt = select(func.count()).select_from(User)
    if q:
        pattern = f"%{q.lower()}%"
        cond = or_(
            func.lower(User.username).like(pattern),
            func.lower(User.display_name).like(pattern),
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = (await db.execute(count_stmt)).scalar_one()
    users = (
        await db.execute(stmt.order_by(User.created_at.desc()).limit(limit).offset(offset))
    ).scalars().all()

    followed_ids: set[UUID] = set()
    if current and users:
        user_ids = [u.id for u in users]
        rows = (
            await db.execute(
                select(UserFollow.followee_id).where(
                    UserFollow.follower_id == current.id,
                    UserFollow.followee_id.in_(user_ids),
                )
            )
        ).scalars().all()
        followed_ids = set(rows)

    items = [
        UserProfileOut(
            id=u.id,
            username=u.username,
            email=None,
            display_name=u.display_name,
            avatar_url=u.avatar_url,
            bio=u.bio,
            followers_count=u.followers_count,
            following_count=u.following_count,
            is_followed_by_me=u.id in followed_ids,
            created_at=u.created_at,
        )
        for u in users
    ]
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{user_id}", response_model=UserProfileOut)
async def get_user_profile(
    user_id: UUID,
    current: CurrentUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileOut:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    is_followed = False
    if current and current.id != user_id:
        follow = await db.get(UserFollow, (current.id, user_id))
        is_followed = follow is not None

    return UserProfileOut(
        id=user.id,
        username=user.username,
        email=user.email if (current and current.id == user_id) else None,
        display_name=user.display_name,
        avatar_url=user.avatar_url,
        bio=user.bio,
        followers_count=user.followers_count,
        following_count=user.following_count,
        is_followed_by_me=is_followed,
        created_at=user.created_at,
    )


@router.post("/{user_id}/follow", response_model=FollowStatusOut)
async def follow_user(
    user_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FollowStatusOut:
    if current.id == user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot follow yourself"
        )
    follower = await _ensure_user_exists(db, current)
    followee = await db.get(User, user_id)
    if followee is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    existing = await db.get(UserFollow, (follower.id, followee.id))
    if existing is None:
        db.add(UserFollow(follower_id=follower.id, followee_id=followee.id))
        follower.following_count += 1
        followee.followers_count += 1
        await db.commit()
        await kafka_producer.publish(
            topic=Topics.USER_FOLLOW_CHANGED,
            key=str(follower.id),
            payload={
                "follower_id": str(follower.id),
                "followee_id": str(followee.id),
                "action": "FOLLOWED",
            },
        )
    return FollowStatusOut(
        follower_id=follower.id,
        followee_id=followee.id,
        following=True,
        followers_count=followee.followers_count,
    )


@router.delete("/{user_id}/follow", response_model=FollowStatusOut)
async def unfollow_user(
    user_id: UUID,
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FollowStatusOut:
    follower = await _ensure_user_exists(db, current)
    followee = await db.get(User, user_id)
    if followee is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    existing = await db.get(UserFollow, (follower.id, followee.id))
    if existing is not None:
        await db.delete(existing)
        follower.following_count = max(0, follower.following_count - 1)
        followee.followers_count = max(0, followee.followers_count - 1)
        await db.commit()
        await kafka_producer.publish(
            topic=Topics.USER_FOLLOW_CHANGED,
            key=str(follower.id),
            payload={
                "follower_id": str(follower.id),
                "followee_id": str(followee.id),
                "action": "UNFOLLOWED",
            },
        )
    return FollowStatusOut(
        follower_id=follower.id,
        followee_id=followee.id,
        following=False,
        followers_count=followee.followers_count,
    )


@router.get("/{user_id}/followers", response_model=list[UserProfileOut])
async def list_followers(
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> list[UserProfileOut]:
    rows = (
        await db.execute(
            select(User)
            .join(UserFollow, UserFollow.follower_id == User.id)
            .where(UserFollow.followee_id == user_id)
            .order_by(UserFollow.created_at.desc())
        )
    ).scalars().all()
    return [UserProfileOut.model_validate(u) for u in rows]


@router.get("/{user_id}/following", response_model=list[UserProfileOut])
async def list_following(
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> list[UserProfileOut]:
    rows = (
        await db.execute(
            select(User)
            .join(UserFollow, UserFollow.followee_id == User.id)
            .where(UserFollow.follower_id == user_id)
            .order_by(UserFollow.created_at.desc())
        )
    ).scalars().all()
    return [UserProfileOut.model_validate(u) for u in rows]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.auto_create_tables:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    await kafka_producer.start()
    await kafka_consumer.start()
    yield
    await kafka_consumer.stop()
    await kafka_producer.stop()
    await engine.dispose()


app = FastAPI(title="User Service", version="0.1.0", lifespan=lifespan)
app.add_middleware(CorrelationIdMiddleware)
setup_metrics(app, settings.service_name)
app.include_router(create_health_router(settings.service_name, {"database": check_db_ready}))
app.include_router(router)
