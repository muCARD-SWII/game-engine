from ...domain.shared.game_session import GameStatus
from ...domain.shared.player import PlayerStatus
from ..game_locks import GameLocks
from ..ports.broadcaster import Broadcaster
from ..ports.game_repository import GameRepository


class NotifyConnection:
    def __init__(self, repository: GameRepository, broadcaster: Broadcaster, locks: GameLocks):
        self._repo = repository
        self._broadcaster = broadcaster
        self._locks = locks

    async def execute(self, game_id: str, player_id: str, connected: bool) -> None:
        async with self._locks.for_game(game_id):
            record = await self._repo.get(game_id)
            if record is None or record.session.status == GameStatus.FINISHED:
                return
            player = record.session.players.get(player_id)
            if player is None or player.status == PlayerStatus.LEFT:
                return
            record.sequence += 1
            await self._repo.save(record)
            await self._broadcaster.broadcast(game_id, {
                "type": "event", "sequence": record.sequence,
                "name": "PLAYER_RECONNECTED" if connected else "PLAYER_DISCONNECTED",
                "payload": {"playerId": player_id},
            })