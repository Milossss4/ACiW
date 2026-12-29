import logging
from functools import lru_cache
from typing import Any
from uuid import UUID

import jwt
from fastapi import Header, HTTPException, status
from jwt import PyJWKClient
from pydantic import BaseModel, Field

from shared.config import BaseServiceSettings

logger = logging.getLogger(__name__)


class CurrentUser(BaseModel):
    id: UUID
    username: str
    email: str = ""
    display_name: str = ""
    roles: list[str] = Field(default_factory=list)


class JWKSValidator:
    def __init__(
        self,
        jwks_url: str,
        issuer: str | None = None,
        verify_audience: bool = False,
        audience: str | None = None,
    ) -> None:
        self._jwks_client = PyJWKClient(jwks_url, cache_keys=True, lifespan=300)
        self._issuer = issuer
        self._verify_audience = verify_audience
        self._audience = audience

    def decode_token(self, token: str) -> dict[str, Any]:
        signing_key = self._jwks_client.get_signing_key_from_jwt(token)
        options = {"verify_aud": self._verify_audience}
        kwargs: dict[str, Any] = {
            "algorithms": ["RS256", "RS384", "RS512", "ES256"],
            "options": options,
        }
        if self._issuer:
            kwargs["issuer"] = self._issuer
        if self._verify_audience and self._audience:
            kwargs["audience"] = self._audience
        return jwt.decode(token, signing_key.key, **kwargs)

    def to_current_user(self, claims: dict[str, Any]) -> CurrentUser:
        sub = claims.get("sub")
        if not sub:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token missing 'sub' claim",
            )
        realm_roles = claims.get("realm_access", {}).get("roles", [])
        username = claims.get("preferred_username") or claims.get("email") or str(sub)
        display_name = claims.get("name") or username
        return CurrentUser(
            id=UUID(sub),
            username=username,
            email=claims.get("email", ""),
            display_name=display_name,
            roles=list(realm_roles),
        )


@lru_cache(maxsize=1)
def _get_default_settings() -> BaseServiceSettings:
    return BaseServiceSettings()


@lru_cache(maxsize=1)
def _get_default_validator() -> JWKSValidator:
    settings = _get_default_settings()
    return JWKSValidator(
        jwks_url=settings.keycloak_jwks_url,
        issuer=settings.keycloak_issuer or None,
        verify_audience=settings.keycloak_verify_audience,
        audience=settings.keycloak_audience,
    )


def _extract_user_from_headers(
    x_user_id: str | None,
    x_user_username: str | None,
    x_user_email: str | None,
    x_user_name: str | None,
    x_user_roles: str | None,
) -> CurrentUser | None:
    if not x_user_id:
        return None
    try:
        user_uuid = UUID(x_user_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid X-User-Id header",
        ) from exc
    username = x_user_username or str(user_uuid)
    roles = [r.strip() for r in (x_user_roles or "").split(",") if r.strip()]
    return CurrentUser(
        id=user_uuid,
        username=username,
        email=x_user_email or "",
        display_name=x_user_name or username,
        roles=roles,
    )


async def get_optional_user(
    authorization: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None),
    x_user_username: str | None = Header(default=None),
    x_user_email: str | None = Header(default=None),
    x_user_name: str | None = Header(default=None),
    x_user_roles: str | None = Header(default=None),
) -> CurrentUser | None:
    settings = _get_default_settings()
    if settings.auth_trust_gateway_headers:
        header_user = _extract_user_from_headers(
            x_user_id, x_user_username, x_user_email, x_user_name, x_user_roles
        )
        if header_user is not None:
            return header_user

    if not authorization:
        return None

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header format",
        )

    token = parts[1]
    try:
        validator = _get_default_validator()
        claims = validator.decode_token(token)
        return validator.to_current_user(claims)
    except jwt.PyJWTError as exc:
        logger.warning("JWT verification failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        ) from exc


async def get_current_user(
    authorization: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None),
    x_user_username: str | None = Header(default=None),
    x_user_email: str | None = Header(default=None),
    x_user_name: str | None = Header(default=None),
    x_user_roles: str | None = Header(default=None),
) -> CurrentUser:
    user = await get_optional_user(
        authorization=authorization,
        x_user_id=x_user_id,
        x_user_username=x_user_username,
        x_user_email=x_user_email,
        x_user_name=x_user_name,
        x_user_roles=x_user_roles,
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    return user
