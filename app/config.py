from pathlib import Path
from typing import Literal, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "notification-service"
    APP_VERSION: str = "0.1.0"
    APP_ENV: Literal["development", "test", "production"] = "development"

    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # Production requires PostgreSQL DATABASE_URL and INTERNAL_SERVICE_TOKEN.
    DATABASE_URL: Optional[str] = None
    INTERNAL_SERVICE_TOKEN: Optional[str] = None
    CORS_ORIGINS: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def parsed_cors_origins(self) -> list[str]:
        raw = self.CORS_ORIGINS.strip()
        if raw:
            origins = [item.strip() for item in raw.split(",") if item.strip()]
            return [o for o in origins if o != "*"]
        if self.APP_ENV == "production":
            return []
        return ["http://localhost:5173", "http://127.0.0.1:5173"]

    @property
    def resolved_database_url(self) -> str:
        raw = (self.DATABASE_URL or "").strip()
        if raw.startswith("postgres://"):
            raw = "postgresql+psycopg://" + raw[len("postgres://") :]
        elif raw.startswith("postgresql://"):
            raw = "postgresql+psycopg://" + raw[len("postgresql://") :]

        if self.APP_ENV == "production":
            if not raw:
                raise RuntimeError(
                    "DATABASE_URL is required when APP_ENV=production. "
                    "Configure a PostgreSQL connection string (postgresql+psycopg://...)."
                )
            if not raw.startswith("postgresql+psycopg://"):
                raise RuntimeError(
                    "Production mode requires PostgreSQL (postgresql+psycopg://...). "
                    "SQLite is disallowed in production."
                )
            return raw

        if not raw:
            data_dir = Path("data")
            data_dir.mkdir(parents=True, exist_ok=True)
            return "sqlite:///./data/notification_service.db"

        return raw

    def validate_production_requirements(self) -> None:
        """Fail closed on startup if required production configuration is missing."""
        _ = self.resolved_database_url
        if self.APP_ENV == "production":
            token = (self.INTERNAL_SERVICE_TOKEN or "").strip()
            if not token or "replace_with_" in token:
                raise RuntimeError(
                    "INTERNAL_SERVICE_TOKEN is required when APP_ENV=production."
                )


settings = Settings()
