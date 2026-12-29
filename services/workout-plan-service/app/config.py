from shared.config import BaseServiceSettings


class PlanServiceSettings(BaseServiceSettings):
    service_name: str = "workout-plan-service"
    database_url: str = (
        "postgresql+asyncpg://plan_svc:plan_svc_local_pw@localhost:5432/workout_plan_db"
    )
    auto_create_tables: bool = True


settings = PlanServiceSettings()
