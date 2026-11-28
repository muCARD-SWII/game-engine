from typing import Optional

from ..shared.actions import Action
from ..shared.card import CardType
from ..shared.deck import Deck
from ..shared.errors import DomainError, ErrorCode
from ..shared.events import (DomainEvent, EventName, card_played, direction_changed, eliminated,
                             turn_changed)
from ..shared.game_rules import GameRules, Handler, PlayerMode
from ..shared.game_session import GameMode, GameSession, GameStatus
from ..shared.payload import validate_payload
from ..shared.player import Player, PlayerStatus
from .deck import build_stop99_deck
from .state import Stop99State


class Stop99Rules(GameRules):
    mode = GameMode.STOP99
    min_players = 2
    max_players = 4
    HAND_SIZE = 4
    MAX_TOTAL = 99

    def _setup(self, s: GameSession) -> list[DomainEvent]:
        s.deck = Deck(build_stop99_deck(), s.rng)
        for p in s.players.values():
            p.hand = s.deck.draw_many(self.HAND_SIZE)
        s.state = Stop99State()
        return self._start_turn(s)

    def _handlers(self) -> dict[str, Handler]:
        return {Action.PLAY_CARD: self._play}

    def _active_mode(self, s, pid) -> str:
        return PlayerMode.IN_TURN if s.current_player_id == pid else PlayerMode.WAITING

    def allowed_actions(self, mode: str) -> set[str]:
        return {Action.PLAY_CARD} if mode == PlayerMode.IN_TURN else set()

    def table_view(self, s: GameSession) -> dict:
        st: Stop99State = s.state
        return {"players": self._players_public(s), "currentTurn": s.current_player_id,
                "direction": s.turn_order.direction, "total": st.total,
                "cardsToPlay": st.plays_remaining}

    # ------------------------------------------------------------------ comandos
    def _play(self, s, pid, payload) -> list[DomainEvent]:
        payload = validate_payload(payload, required={"cardId": str})
        st: Stop99State = s.state
        p = s.players[pid]
        card = p.get_card(payload["cardId"])
        if card.type == CardType.STOP99:                  # solo se descartan en bloque, nunca se juegan
            raise DomainError(ErrorCode.STOP99_CARD_NOT_PLAYABLE)

        # ---- validado: a partir de aquí se muta
        p.remove(card.card_id)
        s.deck.discard(card)
        events = [card_played(pid, card)]
        new_total = st.total
        if card.type == CardType.NUMBER:
            new_total += card.value
        elif card.type == CardType.SUBTRACT:
            new_total = max(0, st.total - card.value)
        elif card.type == CardType.REVERSE:
            events.append(direction_changed(s.turn_order.reverse()))
        elif card.type == CardType.DOUBLE_PLAY:
            st.next_plays = 2

        if new_total > self.MAX_TOTAL:                    # se pasó de 99: eliminado, la carta no suma
            return events + self._eliminate_and_continue(s, pid, "OVER_99")
        st.total = new_total
        st.plays_remaining -= 1
        if st.plays_remaining > 0:                        # Bota 2: aún debe jugar otra carta
            if self._playable_count(p) < st.plays_remaining:
                return events + self._eliminate_and_continue(s, pid, "CANNOT_PLAY_TWO")
            return events
        while len(p.hand) < self.HAND_SIZE:               # repone la mano al terminar el turno
            c = s.deck.draw()
            if c is None:
                break
            p.add(c)
        return events + self._advance(s) + self._start_turn(s)

    # ------------------------------------------------------------------ internos
    def _playable_count(self, p: Player) -> int:
        return sum(1 for c in p.hand if c.type != CardType.STOP99)

    def _advance(self, s, remove: Optional[str] = None) -> list[DomainEvent]:
        """Pasa el turno (opcionalmente sacando al jugador actual) y fija cuántas cartas juega el siguiente."""
        st: Stop99State = s.state
        nxt = s.turn_order.advance()
        if remove:
            s.turn_order.remove(remove)
        st.plays_remaining, st.next_plays = st.next_plays, 1
        if st.plays_remaining == 2:
            return [DomainEvent(EventName.DOUBLE_PLAY_PENDING, {"targetPlayerId": nxt, "cardsToPlay": 2})]
        return []

    def _eliminate(self, s, pid: str, reason: str) -> list[DomainEvent]:
        p = s.players[pid]
        p.status = PlayerStatus.ELIMINATED
        s.out_order.append(pid)
        for c in p.hand:
            s.deck.discard(c)
        p.hand = []
        events = [eliminated(pid, reason)] + self._advance(s, remove=pid)
        return events + self._finish_if_last(s)

    def _eliminate_and_continue(self, s, pid: str, reason: str) -> list[DomainEvent]:
        events = self._eliminate(s, pid, reason)
        return events if s.status == GameStatus.FINISHED else events + self._start_turn(s)

    def _start_turn(self, s) -> list[DomainEvent]:
        """Inicio de turno: descarte masivo automático y chequeo de 'Bota 2' imposible."""
        st: Stop99State = s.state
        events: list[DomainEvent] = []
        while True:
            pid = s.current_player_id
            p = s.players[pid]
            for _ in range(10):                           # guarda anti-bucle
                if len(p.hand) == self.HAND_SIZE and all(c.type == CardType.STOP99 for c in p.hand):
                    for c in p.hand:
                        s.deck.discard(c)
                    p.hand = s.deck.draw_many(self.HAND_SIZE)
                    events.append(DomainEvent(EventName.STOP99_DISCARD, {"playerId": pid}))
                else:
                    break
            if st.plays_remaining == 2 and self._playable_count(p) < 2:
                events += self._eliminate(s, pid, "CANNOT_PLAY_TWO")
                if s.status == GameStatus.FINISHED:
                    return events
                continue
            return events + [turn_changed(pid)]

    def _on_player_out(self, s, pid, was_current) -> list[DomainEvent]:
        if not was_current:
            s.turn_order.remove(pid)
            return self._finish_if_last(s)
        st: Stop99State = s.state
        s.turn_order.remove(pid)                          # el turno queda en el siguiente
        st.plays_remaining, st.next_plays = st.next_plays, 1
        events = self._finish_if_last(s)
        return events if events else self._start_turn(s)
