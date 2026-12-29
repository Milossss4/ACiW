from shared.config import BaseServiceSettings


class UserServiceSettings(BaseServiceSettings):
    service_name: str = "user-service"
    database_url: str = "postgresql+asyncpg://user_svc:user_svc_local_pw@localhost:5432/user_db"
    auto_create_tables: bool = True


settings = UserServiceSettings()
