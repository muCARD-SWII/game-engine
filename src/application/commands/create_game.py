import logging
from dataclasses import dataclass

from ...domain.registry import RulesRegistry
from ...domain.shared.game_session import GameMode, GameSession
from ..envelopes import SequencedEvent
from ..integration_events import to_integration_events
from ..ports.event_publisher import EventPublisher
from ..ports.game_repository import GameRecord, GameRepository

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CreateGameInput:
    game_id: str
    mode: GameMode
    players: list[tuple[str, str]]   # (player_id, username) en orden de asiento


class CreateGame:
    def __init__(self, repository: GameRepository, registry: RulesRegistry, publisher: EventPublisher):
        self._repo = repository
        self._registry = registry
        self._publisher = publisher

    async def execute(self, data: CreateGameInput) -> list[SequencedEvent]:
        if await self._repo.get(data.game_id) is not None:
            return []                                    # reintento del Lobby: ya existe
        session = GameSession.create(data.game_id, data.mode, data.players)
        domain_events = self._registry.get(data.mode).start(session)   # ValueError si hay jugadores de más o de menos
        record = GameRecord(session)
        sequenced = []
        for e in domain_events:
            record.sequence += 1
            sequenced.append(SequencedEvent(record.sequence, e))
        await self._repo.save(record)
        try:
            await self._publisher.publish(data.game_id,
                                          to_integration_events(data.game_id, data.mode, sequenced))
        except Exception:
            logger.exception("No se pudo publicar a Kafka (partida %s)", data.game_id)
        return sequenced