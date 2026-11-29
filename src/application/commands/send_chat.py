import json
from datetime import datetime, timezone

from ...domain.shared.errors import DomainError, ErrorCode
from ...domain.shared.player import PlayerStatus
from ..game_locks import GameLocks
from ..ports.broadcaster import Broadcaster
from ..ports.game_repository import GameRepository

MAX_CHAT_LENGTH = 500


class SendChat:
    def __init__(self, repository: GameRepository, broadcaster: Broadcaster, locks: GameLocks):
        self._repo = repository
        self._broadcaster = broadcaster
        self._locks = locks

    async def execute(self, game_id: str, player_id: str, command_id: str, text) -> None:
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_CHAT_LENGTH:
            raise DomainError(ErrorCode.INVALID_PAYLOAD, f"text debe ser un string de 1 a {MAX_CHAT_LENGTH} caracteres")
        text = text.strip()
        async with self._locks.for_game(game_id):
            record = await self._repo.get(game_id)
            if record is None:
                raise DomainError(ErrorCode.ROOM_NOT_FOUND, game_id)
            player = record.session.player(player_id)
            if player.status == PlayerStatus.LEFT:
                raise DomainError(ErrorCode.NOT_IN_GAME, player_id)

            fingerprint = json.dumps({"chat": text}, ensure_ascii=False)
            known = record.processed_commands.get(command_id)
            if known is not None:
                if known != fingerprint:
                    raise DomainError(ErrorCode.COMMAND_ID_REUSED, command_id)
                return                                    # reintento: no se reenvía
            record.processed_commands[command_id] = fingerprint
            record.sequence += 1
            await self._repo.save(record)
            await self._broadcaster.broadcast(game_id, {
                "type": "chat", "sequence": record.sequence,
                "from": {"playerId": player.player_id, "username": player.username},
                "text": text, "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            })