"""Eventos de dominio. El dominio NO asigna `sequence`: lo hace la capa de aplicación al publicarlos.
`to=None` -> broadcast a la sala; `to="pX"` -> solo ese jugador."""
from dataclasses import dataclass, field
from typing import Any, Optional

from .card import Card


@dataclass(frozen=True)
class DomainEvent:
    name: str
    payload: dict[str, Any] = field(default_factory=dict)
    to: Optional[str] = None


class EventName:
    # Del protocolo
    GAME_STARTED = "GAME_STARTED"
    TURN_CHANGED = "TURN_CHANGED"
    PLAYER_LEFT = "PLAYER_LEFT"
    LEFT_GAME = "LEFT_GAME"
    ELIMINATED = "ELIMINATED"
    GAME_OVER = "GAME_OVER"
    CARD_DRAWN = "CARD_DRAWN"
    PLAYER_STOOD = "PLAYER_STOOD"
    FROZEN = "FROZEN"
    MINUS_USED = "MINUS_USED"
    SECOND_CHANCE_USED = "SECOND_CHANCE_USED"
    TURN_SKIPPED = "TURN_SKIPPED"
    DIRECTION_CHANGED = "DIRECTION_CHANGED"
    COLOR_CHANGED = "COLOR_CHANGED"
    SOLO = "SOLO"
    SOLO_CAUGHT = "SOLO_CAUGHT"
    STOP99_DISCARD = "STOP99_DISCARD"
    DOUBLE_PLAY_PENDING = "DOUBLE_PLAY_PENDING"
    # NUEVOS (no están en el protocolo todavía; agregarlos al documento)
    CARD_PLAYED = "CARD_PLAYED"
    PLAYER_BUSTED = "PLAYER_BUSTED"
    SEVEN_UNIQUE = "SEVEN_UNIQUE"
    ROUND_STARTED = "ROUND_STARTED"
    ROUND_ENDED = "ROUND_ENDED"


def game_started(players: list[str]) -> DomainEvent:
    return DomainEvent(EventName.GAME_STARTED, {"players": players})

def turn_changed(pid: str) -> DomainEvent:
    return DomainEvent(EventName.TURN_CHANGED, {"playerId": pid})

def player_left(pid: str) -> DomainEvent:
    return DomainEvent(EventName.PLAYER_LEFT, {"playerId": pid})

def left_game(pid: str) -> DomainEvent:
    return DomainEvent(EventName.LEFT_GAME, {}, to=pid)

def eliminated(pid: str, reason: str) -> DomainEvent:
    return DomainEvent(EventName.ELIMINATED, {"playerId": pid, "reason": reason})

def game_over(winner: str, results: list[dict]) -> DomainEvent:
    return DomainEvent(EventName.GAME_OVER, {"winnerId": winner, "results": results})

def card_drawn(pid: str) -> DomainEvent:
    return DomainEvent(EventName.CARD_DRAWN, {"playerId": pid})

def card_played(pid: str, card: Card) -> DomainEvent:
    return DomainEvent(EventName.CARD_PLAYED, {"playerId": pid, "card": card.to_dict()})

def turn_skipped(pid: str) -> DomainEvent:
    return DomainEvent(EventName.TURN_SKIPPED, {"playerId": pid})

def direction_changed(direction: int) -> DomainEvent:
    return DomainEvent(EventName.DIRECTION_CHANGED, {"direction": direction})

def solo_caught(victim: str, by: str) -> DomainEvent:
    return DomainEvent(EventName.SOLO_CAUGHT, {"playerId": victim, "caughtBy": by})