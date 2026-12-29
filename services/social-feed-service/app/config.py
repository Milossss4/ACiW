from shared.config import BaseServiceSettings


class SocialFeedSettings(BaseServiceSettings):
    service_name: str = "social-feed-service"
    database_url: str = (
        "postgresql+asyncpg://feed_svc:feed_svc_local_pw@localhost:5432/social_feed_db"
    )
    auto_create_tables: bool = True
    feed_cache_ttl_seconds: int = 45


settings = SocialFeedSettings()
