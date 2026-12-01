from functools import lru_cache

from pymongo import MongoClient
from pymongo.collection import Collection

from app.core.config import get_settings


@lru_cache
def get_client() -> MongoClient:
    return MongoClient(get_settings().mongo_uri, serverSelectionTimeoutMS=3000)


def get_products_collection() -> Collection:
    return get_client()[get_settings().mongo_db]["products"]
