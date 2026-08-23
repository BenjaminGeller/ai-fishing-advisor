from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5"
    advisor_max_tokens: int = 4096
    advisor_daily_limit: int = 20

    database_url: str = "sqlite:///./fishing.db"

    noaa_max_station_km: float = 50.0
    external_timeout_s: float = 15.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
