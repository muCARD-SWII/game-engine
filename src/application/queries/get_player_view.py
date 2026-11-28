from typing import Optional

from ...domain.registry import RulesRegistry
from ...domain.shared.errors import DomainError, ErrorCode
from ...domain.shared.player import PlayerStatus
from ..envelopes import view_envelope
from ..ports.game_repository import GameRepository


class GetPlayerView:
    def __init__(self, repository: GameRepository, registry: RulesRegistry):
        self._repo = repository
        self._registry = registry

    async def execute(self, game_id: str, player_id: str, ack_command_id: Optional[str] = None,
                      last_sequence: Optional[int] = None) -> dict:
        record = await self._repo.get(game_id)
        if record is None:
            raise DomainError(ErrorCode.ROOM_NOT_FOUND, game_id)
        session = record.session
        player = session.player(player_id)                          # NOT_IN_GAME
        if player.status == PlayerStatus.LEFT:
            raise DomainError(ErrorCode.NOT_IN_GAME, player_id)
        if last_sequence is not None and last_sequence > record.sequence:
            raise DomainError(ErrorCode.INVALID_SEQUENCE, str(last_sequence))
        view = self._registry.get(session.mode).build_view(session, player_id)
        return view_envelope(record.sequence, ack_command_id, view)