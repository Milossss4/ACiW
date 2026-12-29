from shared.config import BaseServiceSettings


class BodyMetricsSettings(BaseServiceSettings):
    service_name: str = "body-metrics-service"
    database_url: str = (
        "postgresql+asyncpg://metrics_svc:metrics_svc_local_pw@localhost:5432/body_metrics_db"
    )
    auto_create_tables: bool = True


settings = BodyMetricsSettings()
