from shared.config import BaseServiceSettings


class TrainingLogSettings(BaseServiceSettings):
    service_name: str = "training-log-service"
    database_url: str = (
        "postgresql+asyncpg://log_svc:log_svc_local_pw@localhost:5432/training_log_db"
    )
    auto_create_tables: bool = True


settings = TrainingLogSettings()
