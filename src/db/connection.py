import os
from functools import lru_cache
from urllib.parse import urlparse

from pymongo import MongoClient
from pymongo.database import Database


@lru_cache(maxsize=1)
def get_client() -> MongoClient:
    uri = os.environ.get("MONGO_URI", "mongodb://localhost:27017/telemetry")
    return MongoClient(uri, serverSelectionTimeoutMS=5000)


def get_database() -> Database:
    uri = os.environ.get("MONGO_URI", "mongodb://localhost:27017/telemetry")
    parsed = urlparse(uri)
    db_name = (parsed.path or "/telemetry").lstrip("/") or "telemetry"
    return get_client()[db_name]
