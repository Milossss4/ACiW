import logging
import time
from contextlib import asynccontextmanager

import httpx
import jwt
from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from shared.auth import CurrentUser, JWKSValidator
from shared.events import KafkaEventProducer, Topics
from shared.health import create_health_router
from shared.logging import CorrelationIdMiddleware, configure_logging, get_correlation_id
from shared.metrics import setup_metrics

from app.config import settings

configure_logging(settings.service_name, settings.log_level)
logger = logging.getLogger(__name__)

# Ścieżki dostępne bez JWT (tylko GET)
PUBLIC_GET_PREFIXES = (
    "/api/v1/feed",
    "/api/v1/plans/public",
    "/api/v1/users",
)

HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "host",
    "content-length",
}


class GatewayState:
    http_client: httpx.AsyncClient
    valkey: Redis | None = None
    kafka_producer: KafkaEventProducer
    jwks_validator: JWKSValidator
    seen_users_local: set[str] = set()


state = GatewayState()


def _resolve_upstream(path: str) -> str | None:
    if path.startswith("/api/v1/users"):
        return settings.user_service_url
    if path.startswith("/api/v1/exercises") or path.startswith("/api/v1/plans"):
        return settings.workout_plan_service_url
    if path.startswith("/api/v1/workouts"):
        return settings.training_log_service_url
    if path.startswith("/api/v1/body-metrics"):
        return settings.body_metrics_service_url
    if path.startswith("/api/v1/feed"):
        return settings.social_feed_service_url
    return None


def _is_public_route(method: str, path: str) -> bool:
    if method != "GET":
        return False
    if path == "/api/v1/users/me":
        return False
    if path.startswith("/api/v1/plans/") and path != "/api/v1/plans/public":
        # Pojedynczy plan może być publiczny (serwis zweryfikuje visibility)
        return True
    return any(path.startswith(prefix) for prefix in PUBLIC_GET_PREFIXES)


async def _check_rate_limit(identity: str) -> None:
    if state.valkey is None:
        return
    window = int(time.time() // settings.rate_limit_window_seconds)
    key = f"ratelimit:{identity}:{window}"
    try:
        count = await state.valkey.incr(key)
        if count == 1:
            await state.valkey.expire(key, settings.rate_limit_window_seconds)
        if count > settings.rate_limit_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please try again shortly.",
            )
    except HTTPException:
        raise
    except Exception:
        logger.warning("Valkey rate-limit check failed; allowing request")


async def _maybe_emit_user_registered(user: CurrentUser) -> None:
    user_key = str(user.id)
    if user_key in state.seen_users_local:
        return
    is_new = True
    if state.valkey is not None:
        try:
            added = await state.valkey.sadd("gateway:registered_users", user_key)
            is_new = bool(added)
        except Exception:
            logger.warning("Valkey check for registered user failed")
    state.seen_users_local.add(user_key)
    if is_new:
        await state.kafka_producer.publish(
            topic=Topics.USER_REGISTERED,
            key=user_key,
            payload={
                "user_id": user_key,
                "username": user.username,
                "email": user.email or f"{user.username}@local.invalid",
                "display_name": user.display_name or user.username,
                "avatar_url": None,
            },
        )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    state.http_client = httpx.AsyncClient(timeout=httpx.Timeout(15.0))
    state.jwks_validator = JWKSValidator(
        jwks_url=settings.keycloak_jwks_url,
        issuer=settings.keycloak_issuer or None,
        verify_audience=settings.keycloak_verify_audience,
        audience=settings.keycloak_audience,
    )
    state.kafka_producer = KafkaEventProducer(
        bootstrap_servers=settings.kafka_bootstrap_servers,
        service_name=settings.service_name,
        enabled=settings.kafka_enabled,
    )
    await state.kafka_producer.start()

    try:
        state.valkey = Redis.from_url(settings.valkey_url, decode_responses=True)
        await state.valkey.ping()
        logger.info("Connected to Valkey at %s", settings.valkey_url)
    except Exception:
        logger.warning("Valkey unavailable at startup; continuing without Valkey cache")
        state.valkey = None

    yield

    await state.http_client.aclose()
    await state.kafka_producer.stop()
    if state.valkey is not None:
        await state.valkey.aclose()


app = FastAPI(
    title="Workout Platform API Gateway",
    version="0.1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(CorrelationIdMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
setup_metrics(app, settings.service_name)


async def _check_valkey() -> bool:
    if state.valkey is None:
        return True
    try:
        return bool(await state.valkey.ping())
    except Exception:
        return False


app.include_router(
    create_health_router(
        settings.service_name,
        readiness_checks={"valkey": _check_valkey},
    )
)


@app.api_route(
    "/api/v1/{full_path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)
async def proxy_api(full_path: str, request: Request) -> Response:
    path = f"/api/v1/{full_path}"
    upstream_base = _resolve_upstream(path)
    if upstream_base is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown API route")

    auth_header = request.headers.get("authorization")
    current_user: CurrentUser | None = None

    if auth_header:
        parts = auth_header.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Authorization header",
            )
        try:
            claims = state.jwks_validator.decode_token(parts[1])
            current_user = state.jwks_validator.to_current_user(claims)
            await _maybe_emit_user_registered(current_user)
        except jwt.PyJWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token",
            ) from exc
    elif not _is_public_route(request.method, path):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    client_ip = request.client.host if request.client else "unknown"
    rate_identity = str(current_user.id) if current_user else client_ip
    await _check_rate_limit(rate_identity)

    forward_headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in HOP_BY_HOP_HEADERS and not k.lower().startswith("x-user-")
    }
    correlation_id = get_correlation_id()
    if correlation_id:
        forward_headers["X-Correlation-Id"] = correlation_id

    if current_user is not None:
        forward_headers["X-User-Id"] = str(current_user.id)
        forward_headers["X-User-Username"] = current_user.username
        forward_headers["X-User-Email"] = current_user.email
        forward_headers["X-User-Name"] = current_user.display_name
        forward_headers["X-User-Roles"] = ",".join(current_user.roles)

    query = request.url.query
    target_url = f"{upstream_base}{path}" + (f"?{query}" if query else "")
    body = await request.body()

    try:
        upstream_resp = await state.http_client.request(
            method=request.method,
            url=target_url,
            headers=forward_headers,
            content=body,
        )
    except httpx.RequestError as exc:
        logger.error("Upstream request failed (%s): %s", target_url, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Upstream microservice unavailable",
        ) from exc

    response_headers = {
        k: v
        for k, v in upstream_resp.headers.items()
        if k.lower() not in HOP_BY_HOP_HEADERS
    }
    return Response(
        content=upstream_resp.content,
        status_code=upstream_resp.status_code,
        headers=response_headers,
        media_type=upstream_resp.headers.get("content-type"),
    )
