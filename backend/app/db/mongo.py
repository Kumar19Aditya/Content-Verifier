"""MongoDB access through PyMongo's async client. This app uses only `settings.mongodb_db`."""

from __future__ import annotations

from typing import Any

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

Document = dict[str, Any]


def create_mongo_client(uri: str) -> AsyncMongoClient[Document]:
    return AsyncMongoClient(
        uri,
        serverSelectionTimeoutMS=3_000,
        connectTimeoutMS=3_000,
        tz_aware=True,
        appname="ha-copilot",
    )


def get_database(client: AsyncMongoClient[Document], name: str) -> AsyncDatabase[Document]:
    return client[name]
