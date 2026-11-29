import asyncio
from collections import defaultdict


class GameLocks:
    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    def for_game(self, game_id: str) -> asyncio.Lock:
        return self._locks[game_id]