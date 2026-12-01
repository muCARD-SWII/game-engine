"""GameRecord <-> documento Mongo.

Verificar mas adelante esto, no entendi bien esa parte.

Reglas:
- Los diccionarios cuyas claves vienen de afuera (playerId, commandId) se guardan como lista de pares
  [clave, valor]: Mongo no permite '.' ni '$' en nombres de campo y esos ids no los controlamos.
- Todo se escribe explícitamente (sin asdict ni enums crudos) para que el formato sea estable.
- `schemaVersion` permite migrar documentos si el formato cambia.
"""
import random

from ....application.ports.game_repository import GameRecord
from ....domain.shared.card import Card, Color
from ....domain.shared.deck import Deck
from ....domain.shared.game_session import GameMode, GameSession, GameStatus
from ....domain.shared.player import Player, PlayerStatus
from ....domain.shared.turn_order import TurnOrder
from ....domain.sixseven.state import RoundStatus, SixSevenState
from ....domain.solo.state import SoloState
from ....domain.stop99.state import Stop99State

SCHEMA_VERSION = 1


# ---------------------------------------------------------------- utilidades
def _pairs(d: dict, conv=lambda v: v) -> list:
    return [[k, conv(v)] for k, v in d.items()]


def _unpairs(pairs: list, conv=lambda v: v) -> dict:
    return {k: conv(v) for k, v in pairs}


def _rng_to_doc(rng: random.Random) -> dict:
    version, internal, gauss = rng.getstate()
    return {"version": version, "internal": list(internal), "gauss": gauss}


def _rng_from_doc(d: dict) -> random.Random:
    rng = random.Random()
    rng.setstate((d["version"], tuple(d["internal"]), d["gauss"]))
    return rng


def _player_to_doc(p: Player) -> dict:
    return {"playerId": p.player_id, "username": p.username, "status": p.status.value,
            "hand": [c.to_dict() for c in p.hand]}


def _player_from_doc(d: dict) -> Player:
    return Player(d["playerId"], d["username"], [Card.from_dict(c) for c in d["hand"]],
                  PlayerStatus(d["status"]))


# ---------------------------------------------------------------- estado por modo
def _state_to_doc(mode: GameMode, st) -> dict:
    if mode == GameMode.SOLO:
        return {"topCard": st.top_card.to_dict(), "currentColor": st.current_color.value,
                "drawn": st.drawn, "drawnCardId": st.drawn_card_id,
                "soloPrecalled": st.solo_precalled, "soloExposed": st.solo_exposed,
                "advanceSteps": st.advance_steps}
    if mode == GameMode.STOP99:
        return {"total": st.total, "playsRemaining": st.plays_remaining, "nextPlays": st.next_plays}
    return {"targetPoints": st.target_points, "scores": _pairs(st.scores),
            "roundStatus": _pairs(st.round_status, lambda v: v.value),
            "roundPoints": _pairs(st.round_points), "roundNo": st.round_no,
            "startPos": st.start_pos, "secondChanceUsed": st.second_chance_used,
            "skipped": sorted(st.skipped)}


def _state_from_doc(mode: GameMode, d: dict):
    if mode == GameMode.SOLO:
        return SoloState(top_card=Card.from_dict(d["topCard"]), current_color=Color(d["currentColor"]),
                         drawn=d["drawn"], drawn_card_id=d["drawnCardId"],
                         solo_precalled=d.get("soloPrecalled", False), solo_exposed=d.get("soloExposed"),
                         advance_steps=d["advanceSteps"])
    if mode == GameMode.STOP99:
        return Stop99State(d["total"], d["playsRemaining"], d["nextPlays"])
    return SixSevenState(
        target_points=d["targetPoints"], scores=_unpairs(d["scores"]),
        round_status=_unpairs(d["roundStatus"], RoundStatus), round_points=_unpairs(d["roundPoints"]),
        round_no=d["roundNo"], start_pos=d["startPos"], second_chance_used=d["secondChanceUsed"],
        skipped=set(d["skipped"]))


# ---------------------------------------------------------------- API
def record_to_document(record: GameRecord) -> dict:
    s = record.session
    return {
        "_id": s.game_id,
        "schemaVersion": SCHEMA_VERSION,
        "mode": s.mode.value,
        "status": s.status.value,
        "sequence": record.sequence,
        "players": [_player_to_doc(p) for p in s.players.values()],   # lista: conserva el orden de asiento
        "turnOrder": s.turn_order.snapshot() if s.turn_order else None,
        "deck": s.deck.snapshot() if s.deck else None,
        "state": _state_to_doc(s.mode, s.state) if s.state is not None else None,
        "outOrder": list(s.out_order),
        "results": [dict(r) for r in s.results],
        "rng": _rng_to_doc(s.rng),
        "processedCommands": _pairs(record.processed_commands),
    }


def document_to_record(doc: dict) -> GameRecord:
    if doc.get("schemaVersion") != SCHEMA_VERSION:
        raise ValueError(f"schemaVersion no soportado: {doc.get('schemaVersion')}")
    mode = GameMode(doc["mode"])
    rng = _rng_from_doc(doc["rng"])
    players = [_player_from_doc(p) for p in doc["players"]]
    session = GameSession(
        game_id=doc["_id"], mode=mode, players={p.player_id: p for p in players},
        status=GameStatus(doc["status"]),
        turn_order=TurnOrder.from_snapshot(doc["turnOrder"]) if doc["turnOrder"] else None,
        deck=Deck.from_snapshot(doc["deck"], rng) if doc["deck"] else None,
        state=_state_from_doc(mode, doc["state"]) if doc["state"] is not None else None,
        out_order=list(doc["outOrder"]), results=[dict(r) for r in doc["results"]], rng=rng)
    return GameRecord(session, doc["sequence"], _unpairs(doc["processedCommands"]))