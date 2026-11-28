from datetime import datetime, timezone

from ..domain.shared.events import EventName
from ..domain.shared.game_session import GameMode
from .envelopes import SequencedEvent

_NAMES = {
    EventName.GAME_STARTED: "GameStarted",
    EventName.GAME_OVER: "GameFinished",
    EventName.PLAYER_LEFT: "PlayerAbandoned",
    EventName.CARD_PLAYED: "CardPlayed",
    EventName.TURN_CHANGED: "TurnAdvanced",
}


def to_integration_events(game_id: str, mode: GameMode, events: list[SequencedEvent]) -> list[dict]:
    now = datetime.now(timezone.utc).isoformat()
    out = []
    for se in events:
        name = _NAMES.get(se.event.name)
        if name is None or se.event.to is not None:
            continue
        out.append({"eventId": f"{game_id}:{se.sequence}", "type": name, "version": 1,
                    "gameId": game_id, "mode": mode.value, "sequence": se.sequence,
                    "occurredAt": now, "payload": se.event.payload})
    return out