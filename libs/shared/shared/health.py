from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Response, status

ReadinessCheck = Callable[[], Awaitable[bool]]


def create_health_router(
    service_name: str,
    readiness_checks: dict[str, ReadinessCheck] | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/health", tags=["Health"])
    checks = readiness_checks or {}

    @router.get("/live")
    async def liveness() -> dict[str, str]:
        return {"status": "alive", "service": service_name}

    @router.get("/ready")
    async def readiness(response: Response) -> dict[str, object]:
        results: dict[str, str] = {}
        all_ok = True
        for name, check_fn in checks.items():
            try:
                ok = await check_fn()
            except Exception:
                ok = False
            results[name] = "ok" if ok else "error"
            if not ok:
                all_ok = False

        if not all_ok:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "not_ready", "service": service_name, "checks": results}

        return {"status": "ready", "service": service_name, "checks": results}

    return router
