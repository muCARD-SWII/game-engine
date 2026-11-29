import json
import logging
from ..game_locks import GameLocks
from dataclasses import dataclass

from ...domain.registry import RulesRegistry
from ...domain.shared.errors import DomainError, ErrorCode
from ...domain.shared.game_rules import Command
from ...domain.shared.player import PlayerStatus
from ..envelopes import SequencedEvent, event_envelope, view_envelope
from ..integration_events import to_integration_events
from ..ports.broadcaster import Broadcaster
from ..ports.event_publisher import EventPublisher
from ..ports.game_repository import GameRecord, GameRepository

logger = logging.getLogger(__name__)
MAX_REMEMBERED_COMMANDS = 200


@dataclass(frozen=True)
class ExecuteGameCommandInput:
    game_id: str
    player_id: str       # sale de la conexión autenticada (JWT), NUNCA del payload
    command_id: str
    action: str
    payload: dict


class ExecuteGameCommand:
    def __init__(self, repository: GameRepository, registry: RulesRegistry,
             broadcaster: Broadcaster, publisher: EventPublisher,
             locks: GameLocks | None = None):
        self._repo = repository
        self._registry = registry
        self._broadcaster = broadcaster
        self._publisher = publisher
        self._locks = locks or GameLocks()   # 1 réplica por partida

    async def execute(self, cmd: ExecuteGameCommandInput) -> list[SequencedEvent]:
        """Lanza DomainError si el comando se rechaza (el estado no cambia): el adaptador responde con `error`."""
        async with self._locks.for_game(cmd.game_id):        # el lock también ordena los envíos por sequence
            record = await self._repo.get(cmd.game_id)
            if record is None:
                raise DomainError(ErrorCode.ROOM_NOT_FOUND, cmd.game_id)
            session = record.session

            fingerprint = json.dumps({"a": cmd.action, "p": cmd.payload}, sort_keys=True, default=str)
            known = record.processed_commands.get(cmd.command_id)
            if known is not None:
                if known != fingerprint:
                    raise DomainError(ErrorCode.COMMAND_ID_REUSED, cmd.command_id)
                await self._send_view(record, cmd.player_id, cmd.command_id)   # reintento: no se re-ejecuta
                return []

            rules = self._registry.get(session.mode)
            domain_events = rules.execute(session, cmd.player_id, Command(cmd.action, cmd.payload))

            sequenced = []
            for e in domain_events:
                record.sequence += 1
                sequenced.append(SequencedEvent(record.sequence, e))
            record.processed_commands[cmd.command_id] = fingerprint
            while len(record.processed_commands) > MAX_REMEMBERED_COMMANDS:
                del record.processed_commands[next(iter(record.processed_commands))]
            await self._repo.save(record)

            await self._send_events(cmd.game_id, sequenced)
            await self._send_all_views(record, cmd.player_id, cmd.command_id)
            try:   # best-effort: si Kafka cae, la partida sigue (luego se puede pasar a outbox)
                await self._publisher.publish(
                    cmd.game_id, to_integration_events(cmd.game_id, session.mode, sequenced))
            except Exception:
                logger.exception("No se pudo publicar a Kafka (partida %s)", cmd.game_id)
            return sequenced

    # ------------------------------------------------------------------ envío
    async def _send_events(self, game_id: str, events: list[SequencedEvent]) -> None:
        for se in events:
            msg = event_envelope(se)
            if se.event.to:
                await self._broadcaster.send_to(game_id, se.event.to, msg)
            else:
                await self._broadcaster.broadcast(game_id, msg)

    async def _send_all_views(self, record: GameRecord, ack_player: str, ack_command_id: str) -> None:
        for pid, p in record.session.players.items():
            if p.status != PlayerStatus.LEFT:
                await self._send_view(record, pid, ack_command_id if pid == ack_player else None)

    async def _send_view(self, record: GameRecord, player_id: str, ack_command_id: str | None) -> None:
        session = record.session
        view = self._registry.get(session.mode).build_view(session, player_id)
        await self._broadcaster.send_to(
            session.game_id, player_id, view_envelope(record.sequence, ack_command_id, view))