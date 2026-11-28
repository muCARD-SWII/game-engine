from typing import Optional

from ....application.ports.game_repository import GameRecord, GameRepository


class InMemoryGameRepository(GameRepository):
    def __init__(self) -> None:
        self._games: dict[str, GameRecord] = {}

    async def get(self, game_id: str) -> Optional[GameRecord]:
        return self._games.get(game_id)

    async def save(self, record: GameRecord) -> None:
        self._games[record.session.game_id] = record