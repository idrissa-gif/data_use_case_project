"""Configuration read from the environment (.env is never committed, see .env.example)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = "auth"
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_db: str = "market"
    db_user: str = "auth_svc"
    db_password: str = ""

    jwt_secret: str
    jwt_issuer: str = "market-auth"
    jwt_ttl_seconds: int = 900  # short-lived: a disabled user loses access within 15 min
    kafka_bootstrap: str = ""

    # Dev/demo only: when set and the users table is empty, one account per role is created.
    demo_users_password: str = ""

    @property
    def database_url(self) -> str:
        return (f"postgresql+psycopg://{self.db_user}:{self.db_password}"
                f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}")


@lru_cache
def get_settings() -> Settings:
    return Settings()
