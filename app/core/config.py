from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = "sqlite:///./local.db"
    admin_secret: str = ""
    cricket_provider: str = "cricapi"
    cricket_api_key: str = ""
    cricket_api_base_url: str = "https://api.cricapi.com/v1"
    allowed_hosts: str = "localhost,127.0.0.1,testserver"
    cors_origins: str = ""
    rate_limit_per_minute: int = 60
    heavy_rate_limit_per_minute: int = 10
    request_timeout_seconds: int = 30
    history_zip_url: str = "https://cricsheet.org/downloads/recently_added_7_json.zip"
    retrain_min_new_matches: int = 100
    live_stale_after_seconds: int = 900
    live_sync_seconds: int = 300
    provider_daily_reserve: int = 5

    @property
    def is_prod(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def db_url(self) -> str:
        u = self.database_url
        return "postgresql+psycopg2://" + u.split("://", 1)[1] if u.startswith(("postgres://", "postgresql://")) else u

    @property
    def hosts(self) -> list[str]:
        return [h.strip() for h in self.allowed_hosts.split(",") if h.strip()]

    @property
    def cors(self) -> list[str]:
        return [h.strip() for h in self.cors_origins.split(",") if h.strip()]

    @property
    def admin_enabled(self) -> bool:
        return len(self.admin_secret) >= 24 and self.admin_secret != "change-me"


@lru_cache
def get_settings() -> Settings:
    return Settings()
