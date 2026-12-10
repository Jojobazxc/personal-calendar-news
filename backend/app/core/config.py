from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.recommendations.config import RankingConfig


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Личный календарь и новости"
    database_url: str = "sqlite:///./data/app.db"
    cookie_name: str = "journal_profile"
    cookie_max_age: int = 60 * 60 * 24 * 365
    cookie_secure: bool = False
    allowed_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    trusted_proxy_networks: list[str] = []
    profile_rate_limit: int = 5
    profile_rate_window_seconds: int = 3600
    habit_profile_rate_limit: int = 60
    habit_ip_rate_limit: int = 120
    habit_rate_window_seconds: int = 60
    tarot_profile_rate_limit: int = 10
    tarot_ip_rate_limit: int = 30
    dice_profile_rate_limit: int = 20
    dice_ip_rate_limit: int = 60
    entertainment_rate_window_seconds: int = 60
    timezone: str = "Europe/Moscow"
    news_enabled: bool = True
    news_update_interval_seconds: int = Field(default=900, ge=10)
    news_timeout_seconds: float = Field(default=10, gt=0)
    news_concurrency: int = Field(default=5, ge=1, le=20)
    news_max_response_bytes: int = Field(default=2_000_000, ge=1024)
    news_max_feed_items: int = Field(default=1000, ge=1)
    news_manual_interval_seconds: int = Field(default=60, ge=1)
    news_refresh_profile_rate_limit: int = Field(default=5, ge=1)
    news_refresh_ip_rate_limit: int = Field(default=15, ge=1)
    news_read_profile_rate_limit: int = Field(default=120, ge=1)
    news_read_ip_rate_limit: int = Field(default=600, ge=1)
    recommendations: RankingConfig = Field(default_factory=RankingConfig)
    recommendations_snapshot_limit: int = Field(default=128, ge=1, le=1000)
    recommendations_snapshots_per_profile: int = Field(default=3, ge=1, le=16)
    recommendations_snapshot_seconds: int = Field(default=900, ge=1, le=3600)
    reaction_profile_rate_limit: int = Field(default=30, ge=1)
    reaction_ip_rate_limit: int = Field(default=120, ge=1)
    adaptation_reset_profile_rate_limit: int = Field(default=5, ge=1)
    adaptation_reset_ip_rate_limit: int = Field(default=15, ge=1)


@lru_cache
def get_settings() -> Settings:
    return Settings()
