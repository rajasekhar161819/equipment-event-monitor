
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Equipment Event Monitoring API"

    database_url: str

    redis_url: str = "redis://localhost:6379/0"

    simulator_interval_seconds: int = 3
    simulator_max_rows: int = 500

    scheduler_poll_seconds: int = 10

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )


settings = Settings()
