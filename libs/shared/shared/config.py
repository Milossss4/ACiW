from pydantic_settings import BaseSettings, SettingsConfigDict


class BaseServiceSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    service_name: str = "workout-service"
    environment: str = "local"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/postgres"
    kafka_bootstrap_servers: str = "kafka:9092"
    kafka_enabled: bool = True

    valkey_url: str = "redis://valkey:6379/0"

    keycloak_jwks_url: str = (
        "http://keycloak:8080/auth/realms/workout-platform/protocol/openid-connect/certs"
    )
    keycloak_issuer: str = "http://localhost/auth/realms/workout-platform"
    keycloak_verify_audience: bool = False
    keycloak_audience: str = "workout-frontend"
    auth_trust_gateway_headers: bool = True
