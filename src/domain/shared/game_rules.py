"""Interfaz Strategy `GameRules`: cada juego implementa sus reglas; el motor no conoce los detalles.

Contrato de los handlers: VALIDAN TODO antes de mutar el estado. Si lanzan DomainError, el
estado queda intacto y la capa de aplicación simplemente no guarda snapshot ni publica eventos.
"""
from abc import ABC, abstractmethod
from typing import Callable, Optional

from .actions import Action, KNOWN_ACTIONS
from .errors import DomainError, ErrorCode
from .events import DomainEvent, game_started, left_game, player_left
from .game_session import GameMode, GameSession, GameStatus
from .player import PlayerStatus
from .turn_order import TurnOrder

Handler = Callable[[GameSession, str, dict], list[DomainEvent]]


class PlayerMode:
    """Modos comunes. Cada juego agrega los suyos (DRAWN, SOLO_PENDING, FROZEN, ...)."""
    IN_TURN = "IN_TURN"
    WAITING = "WAITING"
    ELIMINATED = "ELIMINATED"
    LEFT = "LEFT"
    FINISHED = "FINISHED"


class Command:
    """Comando ya parseado por el adaptador: solo `action` y `payload` (sin envelope)."""
    __slots__ = ("action", "payload")

    def __init__(self, action: str, payload: Optional[dict] = None):
        self.action = action
        self.payload = payload if payload is not None else {}


class GameRules(ABC):
    mode: GameMode
    min_players: int = 2
    max_players: int = 4
    OUT_OF_TURN_ACTIONS: frozenset[str] = frozenset()

    # ------------------------------------------------------------------ API pública
    def start(self, s: GameSession) -> list[DomainEvent]:
        if s.status != GameStatus.WAITING:
            raise ValueError("La partida ya inició")
        if not self.min_players <= len(s.players) <= self.max_players:
            raise ValueError(f"{self.mode.value} requiere {self.min_players}-{self.max_players} jugadores")
        s.status = GameStatus.IN_PROGRESS
        s.turn_order = TurnOrder(list(s.players))
        return [game_started(list(s.players))] + self._setup(s)

    def execute(self, s: GameSession, player_id: str, command: Command) -> list[DomainEvent]:
        """Valida y aplica un comando. Devuelve los eventos producidos (sin `sequence`)."""
        action = command.action
        if action not in KNOWN_ACTIONS:
            raise DomainError(ErrorCode.UNKNOWN_ACTION, action)
        player = s.player(player_id)                       # NOT_IN_GAME
        if player.status == PlayerStatus.LEFT:
            raise DomainError(ErrorCode.NOT_IN_GAME, player_id)
        if s.status == GameStatus.WAITING:
            raise DomainError(ErrorCode.GAME_NOT_STARTED)
        if s.status == GameStatus.FINISHED:
            raise DomainError(ErrorCode.GAME_FINISHED)
        if action == Action.LEAVE_GAME:                    # permitido siempre (incluso eliminado)
            return self._leave(s, player_id)
        if player.status == PlayerStatus.ELIMINATED:
            raise DomainError(ErrorCode.PLAYER_ELIMINATED)
        handler = self._handlers().get(action)
        if handler is None:                                # existe en el protocolo, pero no en este juego
            raise DomainError(ErrorCode.ACTION_NOT_ALLOWED_IN_MODE, action)
        self._precheck(s, player_id, action)
        if s.current_player_id != player_id and action not in self.OUT_OF_TURN_ACTIONS:
            raise DomainError(ErrorCode.NOT_YOUR_TURN)
        if action not in self.allowed_actions(self.player_mode(s, player_id)):
            raise DomainError(ErrorCode.ACTION_NOT_ALLOWED_IN_MODE, action)
        return handler(s, player_id, command.payload)

    def player_mode(self, s: GameSession, pid: str) -> str:
        p = s.players[pid]
        if s.status == GameStatus.FINISHED:
            return PlayerMode.FINISHED
        if p.status == PlayerStatus.ELIMINATED:
            return PlayerMode.ELIMINATED
        if p.status == PlayerStatus.LEFT:
            return PlayerMode.LEFT
        if s.status == GameStatus.WAITING:
            return PlayerMode.WAITING
        return self._active_mode(s, pid)

    def build_view(self, s: GameSession, viewer_id: str) -> dict:
        """`payload` del envelope `view` personalizado: estado público + mano PRIVADA del viewer."""
        me = s.player(viewer_id)
        return {
            "mode": self.player_mode(s, viewer_id),
            "you": {"playerId": me.player_id, "status": me.status.value,
                    "hand": [c.to_dict() for c in me.hand]},
            "table": self.table_view(s),
        }

    # ------------------------------------------------------------------ a implementar
    @abstractmethod
    def _setup(self, s: GameSession) -> list[DomainEvent]: ...

    @abstractmethod
    def _handlers(self) -> dict[str, Handler]: ...

    @abstractmethod
    def _active_mode(self, s: GameSession, pid: str) -> str: ...

    @abstractmethod
    def allowed_actions(self, mode: str) -> set[str]: ...

    @abstractmethod
    def table_view(self, s: GameSession) -> dict: ...

    @abstractmethod
    def _on_player_out(self, s: GameSession, pid: str, was_current: bool) -> list[DomainEvent]:
        """Ajusta turnos/estado cuando un jugador activo sale. Debe sacarlo del TurnOrder."""

    def _precheck(self, s: GameSession, pid: str, action: str) -> None:
        """Errores específicos con prioridad sobre NOT_YOUR_TURN (ej. PLAYER_FROZEN)."""

    # ------------------------------------------------------------------ utilidades
    def _leave(self, s: GameSession, pid: str) -> list[DomainEvent]:
        p = s.players[pid]
        was_active = p.status == PlayerStatus.ACTIVE
        was_current = was_active and s.current_player_id == pid
        p.status = PlayerStatus.LEFT
        for c in p.hand:
            s.deck.discard(c)
        p.hand = []
        events = [left_game(pid)]
        if was_active:                                     # PLAYER_LEFT = un jugador ACTIVO abandonó
            events.append(player_left(pid))
            s.out_order.append(pid)
            events += self._on_player_out(s, pid, was_current)
        return events

    def _finish_if_last(self, s: GameSession) -> list[DomainEvent]:
        """Si queda un solo jugador activo, termina la partida (abandono / eliminación)."""
        active = s.active_ids()
        if s.status == GameStatus.IN_PROGRESS and len(active) <= 1:
            return [s.finish(self._ranking(s, active[0] if active else None))]
        return []

    def _ranking(self, s: GameSession, winner: Optional[str]) -> list[str]:
        rest = [pid for pid in s.active_ids() if pid != winner]
        rest.sort(key=lambda pid: len(s.players[pid].hand))
        return ([winner] if winner else []) + rest + list(reversed(s.out_order))

    def _players_public(self, s: GameSession) -> list[dict]:
        return [{"playerId": p.player_id, "username": p.username,
                 "handCount": len(p.hand), "status": p.status.value}
                for p in s.players.values()]
