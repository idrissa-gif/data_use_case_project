"""Configuration read from the environment (.env is never committed, see .env.example)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = "catalog"
    mongo_host: str = "mongo"
    mongo_port: int = 27017
    mongo_db: str = "catalog"
    mongo_catalog_user: str = "catalog_svc"
    mongo_catalog_password: str = ""

    jwt_secret: str
    jwt_issuer: str = "market-auth"
    jwt_ttl_seconds: int = 900  # short-lived: a disabled user loses access within 15 min

    @property
    def mongo_uri(self) -> str:
        # catalog_svc only has readWrite on its own database (db/mongo/init/init.js).
        return (f"mongodb://{self.mongo_catalog_user}:{self.mongo_catalog_password}"
                f"@{self.mongo_host}:{self.mongo_port}/{self.mongo_db}?authSource={self.mongo_db}")


@lru_cache
def get_settings() -> Settings:
    return Settings()
