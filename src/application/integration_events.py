"""Contrato de eventos de integración (Kafka).

Topics (clave de partición = gameId, así los eventos de una partida llegan en orden):
- mucard.game.lifecycle : GameStarted, PlayerAbandoned, PlayerEliminated, GameFinished
- mucard.game.activity  : CardPlayed, TurnAdvanced (alto volumen)
"""
from datetime import datetime, timezone
from typing import Optional

from ..domain.shared.events import DomainEvent, EventName
from ..domain.shared.game_session import GameMode, GameSession
from .envelopes import SequencedEvent

TOPIC_LIFECYCLE = "mucard.game.lifecycle"
TOPIC_ACTIVITY = "mucard.game.activity"
SCHEMA_VERSION = 1

_LIFECYCLE_TYPES = {"GameStarted", "PlayerAbandoned", "PlayerEliminated", "GameFinished"}


def topic_for(event_type: str) -> str:
    return TOPIC_LIFECYCLE if event_type in _LIFECYCLE_TYPES else TOPIC_ACTIVITY


def to_integration_events(session: GameSession, events: list[SequencedEvent]) -> list[dict]:
    """Traduce los eventos de dominio de un comando a eventos de integración. Solo eventos públicos."""
    now = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    abandoned = any(se.event.name == EventName.PLAYER_LEFT for se in events)
    out = []
    for se in events:
        if se.event.to is not None:
            continue
        mapped = _map(session, se.event, abandoned)
        if mapped is None:
            continue
        event_type, payload = mapped
        out.append({"eventId": f"{session.game_id}:{se.sequence}", "type": event_type,
                    "version": SCHEMA_VERSION, "gameId": session.game_id, "mode": session.mode.value,
                    "sequence": se.sequence, "occurredAt": now, "payload": payload})
    return out


def _map(session: GameSession, ev: DomainEvent, abandoned: bool) -> Optional[tuple[str, dict]]:
    n, p = ev.name, ev.payload
    if n == EventName.GAME_STARTED:
        return "GameStarted", {"players": [{"playerId": pid, "username": session.players[pid].username}
                                           for pid in p["players"]]}
    if n == EventName.PLAYER_LEFT:
        return "PlayerAbandoned", {"playerId": p["playerId"]}
    if n == EventName.ELIMINATED:
        return "PlayerEliminated", {"playerId": p["playerId"], "reason": p["reason"]}
    if n == EventName.GAME_OVER:
        return "GameFinished", {
            "winnerId": p["winnerId"],
            "endReason": "ABANDONMENT" if abandoned else "NORMAL",
            "results": [{"playerId": r["playerId"], "position": r["position"],
                         "score": _score(session, r["playerId"])} for r in p["results"]]}
    if n == EventName.CARD_PLAYED:
        return "CardPlayed", {"playerId": p["playerId"], "card": p["card"]}
    if n == EventName.TURN_CHANGED:
        return "TurnAdvanced", {"playerId": p["playerId"]}
    return None


def _score(session: GameSession, player_id: str) -> Optional[int]:
    """Puntaje final: solo SixSeven (los otros juegos no tienen puntaje)."""
    if session.mode == GameMode.SIXSEVEN:
        return session.state.scores.get(player_id)
    return None