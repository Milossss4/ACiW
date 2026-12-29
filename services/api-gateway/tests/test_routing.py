from app.main import _is_public_route, _resolve_upstream


def test_upstream_routing() -> None:
    assert _resolve_upstream("/api/v1/users/me") is not None
    assert _resolve_upstream("/api/v1/plans/123") is not None
    assert _resolve_upstream("/api/v1/exercises") is not None
    assert _resolve_upstream("/api/v1/workouts/sessions") is not None
    assert _resolve_upstream("/api/v1/body-metrics") is not None
    assert _resolve_upstream("/api/v1/feed") is not None
    assert _resolve_upstream("/api/v1/unknown") is None


def test_public_route_rules() -> None:
    assert _is_public_route("GET", "/api/v1/feed") is True
    assert _is_public_route("POST", "/api/v1/feed/posts/1/like") is False
    assert _is_public_route("GET", "/api/v1/users/me") is False
    assert _is_public_route("GET", "/api/v1/users/123") is True
    assert _is_public_route("GET", "/api/v1/plans/public") is True
    assert _is_public_route("POST", "/api/v1/plans") is False
