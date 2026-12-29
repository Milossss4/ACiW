import time

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["service", "method", "path", "status"],
)
HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["service", "method", "path"],
)
HTTP_REQUESTS_IN_PROGRESS = Gauge(
    "http_requests_in_progress",
    "HTTP requests currently in progress",
    ["service"],
)


class PrometheusMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, service_name: str) -> None:  # type: ignore[no-untyped-def]
        super().__init__(app)
        self._service_name = service_name

    async def dispatch(self, request: Request, call_next):  # type: ignore[override]
        if request.url.path == "/metrics":
            return await call_next(request)

        route = request.scope.get("route")
        path_template = getattr(route, "path", request.url.path)

        HTTP_REQUESTS_IN_PROGRESS.labels(service=self._service_name).inc()
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            duration = time.perf_counter() - start
            route = request.scope.get("route")
            path_template = getattr(route, "path", request.url.path)
            HTTP_REQUESTS_IN_PROGRESS.labels(service=self._service_name).dec()
            HTTP_REQUESTS_TOTAL.labels(
                service=self._service_name,
                method=request.method,
                path=path_template,
                status=str(status_code),
            ).inc()
            HTTP_REQUEST_DURATION_SECONDS.labels(
                service=self._service_name,
                method=request.method,
                path=path_template,
            ).observe(duration)


def setup_metrics(app: FastAPI, service_name: str) -> None:
    app.add_middleware(PrometheusMiddleware, service_name=service_name)

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
