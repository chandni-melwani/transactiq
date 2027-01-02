"""Settings, read from environment variables or a local .env file."""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    postgres_user: str = "transactiq"
    postgres_password: SecretStr = SecretStr("")
    postgres_db: str = "transactiq"
    postgres_host: str = "localhost"
    postgres_port: int = 5433
    report_password: SecretStr = SecretStr("")  # only for the Power BI report
    retry_seconds: int = 30  # how often to retry payments that are not scored yet

    def database_url(self, database: str | None = None) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=database or self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
