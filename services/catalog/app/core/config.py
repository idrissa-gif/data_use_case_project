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

    # Product images live on another machine (a small nginx WebDAV store, reached through an SSH tunnel, see
    # scripts/image-store). Reads are public; PUT/DELETE need this user.
    images_store_url: str = "http://host.docker.internal:9000"
    images_store_user: str = ""
    images_store_password: str = ""
    image_max_bytes: int = 900_000          # the gateway refuses request bodies over 1 MB
    media_prefix: str = "/media"            # nginx serves the bucket (read-only) under this path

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
