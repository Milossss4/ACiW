from shared.config import BaseServiceSettings


class GatewaySettings(BaseServiceSettings):
    service_name: str = "api-gateway"
    cors_origins: str = "http://localhost,http://localhost:5173,http://127.0.0.1:5173"
    rate_limit_requests: int = 120
    rate_limit_window_seconds: int = 60

    user_service_url: str = "http://user-service:8001"
    workout_plan_service_url: str = "http://workout-plan-service:8002"
    training_log_service_url: str = "http://training-log-service:8003"
    body_metrics_service_url: str = "http://body-metrics-service:8004"
    social_feed_service_url: str = "http://social-feed-service:8005"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = GatewaySettings()
