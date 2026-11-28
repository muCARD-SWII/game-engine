import random
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from .deck import Deck
from .errors import DomainError, ErrorCode
from .events import DomainEvent, game_over
from .player import Player, PlayerStatus
from .turn_order import TurnOrder


class GameMode(str, Enum):
    SOLO = "SOLO"
    SIXSEVEN = "SIXSEVEN"
    STOP99 = "STOP99"


class GameStatus(str, Enum):
    WAITING = "WAITING"
    IN_PROGRESS = "IN_PROGRESS"
    FINISHED = "FINISHED"


@dataclass
class GameSession:
    """Aggregate root. Estado común + `state` específico de cada modo (SoloState, etc.)."""
    game_id: str
    mode: GameMode
    players: dict[str, Player]
    status: GameStatus = GameStatus.WAITING
    turn_order: Optional[TurnOrder] = None
    deck: Optional[Deck] = None
    state: Any = None
    out_order: list[str] = field(default_factory=list)   # eliminados/salidos, en orden cronológico
    results: list[dict] = field(default_factory=list)
    rng: random.Random = field(default_factory=random.Random, repr=False)

    @classmethod
    def create(cls, game_id: str, mode: GameMode, players: list[tuple[str, str]],
               rng: Optional[random.Random] = None) -> "GameSession":
        """players: lista de (player_id, username) en orden de asiento."""
        return cls(game_id, mode, {pid: Player(pid, name) for pid, name in players},
                   rng=rng or random.Random())

    @property
    def current_player_id(self) -> Optional[str]:
        return self.turn_order.current if self.turn_order else None

    def player(self, player_id: str) -> Player:
        p = self.players.get(player_id)
        if p is None:
            raise DomainError(ErrorCode.NOT_IN_GAME, player_id)
        return p

    def resolve_player(self, ref: str) -> Player:
        """Resuelve un target por playerId o por nickname (SixSeven usa nickname)."""
        p = self.players.get(ref)
        if p is None:
            p = next((x for x in self.players.values() if x.username == ref), None)
        if p is None or p.status == PlayerStatus.LEFT:
            raise DomainError(ErrorCode.INVALID_TARGET, ref)
        return p

    def active_ids(self) -> list[str]:
        return [pid for pid, p in self.players.items() if p.status == PlayerStatus.ACTIVE]

    def finish(self, ranking: list[str]) -> DomainEvent:
        self.status = GameStatus.FINISHED
        seen, ordered = set(), []
        for pid in ranking:
            if pid not in seen:
                seen.add(pid)
                ordered.append(pid)
        self.results = [{"playerId": pid, "position": i + 1} for i, pid in enumerate(ordered)]
        return game_over(ordered[0], self.results)
