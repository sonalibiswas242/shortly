"""Configuration loaded from environment variables (or a .env file)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql://shortly:shortly@localhost:5432/shortly"
    redis_url: str = "redis://localhost:6379/0"
    base_url: str = "http://localhost:8000"
    cache_ttl: int = 3600  # seconds a code->url mapping stays in Redis
    rate_limit: int = 100  # max requests per window, per client IP
    rate_window: int = 60  # window length in seconds

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
