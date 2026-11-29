from datetime import datetime, timezone
from typing import Optional

from ....application.ports.game_repository import GameRecord, GameRepository
from .game_record_serializer import document_to_record, record_to_document


class MongoGameRepository(GameRepository):
    def __init__(self, collection):
        self._col = collection      # pymongo.AsyncMongoClient()[db]["games"]

    async def ensure_indexes(self) -> None:
        await self._col.create_index("status")
        await self._col.create_index("updatedAt")

    async def get(self, game_id: str) -> Optional[GameRecord]:
        doc = await self._col.find_one({"_id": game_id})
        return document_to_record(doc) if doc else None

    async def save(self, record: GameRecord) -> None:
        doc = record_to_document(record)
        doc["updatedAt"] = datetime.now(timezone.utc)
        await self._col.replace_one({"_id": doc["_id"]}, doc, upsert=True)