"""Configuration read from the environment (.env is never committed, see .env.example)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = "orders"
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_db: str = "market"
    db_user: str = "orders_svc"
    db_password: str = ""

    jwt_secret: str
    jwt_issuer: str = "market-auth"
    jwt_ttl_seconds: int = 900  # short-lived: a disabled user loses access within 15 min
    kafka_bootstrap: str = ""

    # Downstream services (called directly on the internal network, with a service_account token).
    catalog_url: str = "http://catalog:8000"
    inventory_url: str = "http://inventory:8000"
    payments_url: str = "http://payments:8000"
    http_timeout_seconds: float = 3.0
    http_retries: int = 2
    breaker_failure_threshold: int = 5
    breaker_reset_seconds: float = 30.0

    @property
    def database_url(self) -> str:
        return (f"postgresql+psycopg://{self.db_user}:{self.db_password}"
                f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}")


@lru_cache
def get_settings() -> Settings:
    return Settings()
