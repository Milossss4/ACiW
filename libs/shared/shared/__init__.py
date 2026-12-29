"""Shared utilities for Workout Platform microservices."""

from shared.auth import CurrentUser, JWKSValidator, get_current_user, get_optional_user
from shared.config import BaseServiceSettings
from shared.events.envelope import EventEnvelope, Topics
from shared.health import create_health_router
from shared.logging import CorrelationIdMiddleware, configure_logging, get_correlation_id
from shared.metrics import setup_metrics
from shared.pagination import PaginatedResponse

__all__ = [
    "BaseServiceSettings",
    "CorrelationIdMiddleware",
    "CurrentUser",
    "EventEnvelope",
    "JWKSValidator",
    "PaginatedResponse",
    "Topics",
    "configure_logging",
    "create_health_router",
    "get_correlation_id",
    "get_current_user",
    "get_optional_user",
    "setup_metrics",
]
