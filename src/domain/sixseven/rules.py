from typing import Optional

from ..shared.actions import Action
from ..shared.card import Card, CardType
from ..shared.deck import Deck
from ..shared.errors import DomainError, ErrorCode
from ..shared.events import DomainEvent, EventName, card_drawn, turn_changed, turn_skipped
from ..shared.game_rules import GameRules, Handler, PlayerMode
from ..shared.game_session import GameMode, GameSession
from ..shared.payload import validate_payload
from ..shared.player import Player
from .deck import build_sixseven_deck, compute_turn_score
from .state import RoundStatus, SixSevenState


class SixSevenRules(GameRules):
    """Cada jugador tiene UN turno por ronda: roba cartas una a una y decide plantarse (STAND)."""
    mode = GameMode.SIXSEVEN
    min_players = 2
    max_players = 4
    TARGET_POINTS = 2000
    ROUND_BONUS = 20      # al que más puntos sumó en la ronda
    SEVEN_BONUS = 15      # por 7 numéricas únicas (la regla dice "bono fijo" sin valor)
    UNIQUE_TO_WIN = 7

    def _setup(self, s: GameSession) -> list[DomainEvent]:
        s.state = SixSevenState(target_points=self.TARGET_POINTS, scores={pid: 0 for pid in s.players})
        return self._start_round(s)

    def _handlers(self) -> dict[str, Handler]:
        return {Action.DRAW_CARD: self._draw, Action.STAND: self._stand,
                Action.USE_FREEZE: self._use_freeze, Action.USE_MINUS: self._use_minus}

    def _active_mode(self, s, pid) -> str:
        if s.current_player_id == pid:
            return PlayerMode.IN_TURN
        rs = s.state.round_status.get(pid)
        return rs.value if rs in (RoundStatus.FROZEN, RoundStatus.STOOD, RoundStatus.BUSTED) \
            else PlayerMode.WAITING

    def allowed_actions(self, mode: str) -> set[str]:
        return {Action.DRAW_CARD, Action.STAND, Action.USE_FREEZE, Action.USE_MINUS} \
            if mode == PlayerMode.IN_TURN else set()

    def _precheck(self, s, pid, action) -> None:
        rs = s.state.round_status.get(pid)
        if rs == RoundStatus.FROZEN:
            raise DomainError(ErrorCode.PLAYER_FROZEN)
        if rs == RoundStatus.STOOD:
            raise DomainError(ErrorCode.PLAYER_ALREADY_STOOD)
        if rs == RoundStatus.BUSTED:
            raise DomainError(ErrorCode.ACTION_NOT_ALLOWED_IN_MODE, "ya perdiste esta ronda")

    def table_view(self, s: GameSession) -> dict:
        st: SixSevenState = s.state
        players = []
        for p in s.players.values():
            rs = st.round_status.get(p.player_id)
            players.append({"playerId": p.player_id, "username": p.username,
                            "handCount": len(p.hand), "status": p.status.value,
                            "roundStatus": rs.value if rs else None,
                            "score": st.scores[p.player_id],
                            "roundPoints": st.round_points.get(p.player_id, 0),
                            "cards": [c.to_dict() for c in p.hand]})   # cartas PÚBLICAS
        return {"players": players, "currentTurn": s.current_player_id, "round": st.round_no,
                "targetPoints": st.target_points, "deckCount": s.deck.remaining}

    # ------------------------------------------------------------------ comandos
    def _draw(self, s, pid, payload) -> list[DomainEvent]:
        validate_payload(payload)
        st: SixSevenState = s.state
        p = s.players[pid]
        card = s.deck.draw()
        if card is None:                                   # mazo agotado: se planta forzosamente
            return self._finish_stand(s, pid)
        events = [card_drawn(pid)]
        if card.type == CardType.NUMBER and any(c.type == CardType.NUMBER and c.value == card.value
                                                for c in p.hand):
            sc = self._find(p, CardType.SECOND_CHANCE)
            if sc is not None and not st.second_chance_used:
                p.remove(sc.card_id)
                s.deck.discard(sc)
                s.deck.discard(card)
                st.second_chance_used = True
                return events + [DomainEvent(EventName.SECOND_CHANCE_USED, {"playerId": pid})]
            return events + self._bust(s, pid, card)
        p.add(card)
        if card.type == CardType.NUMBER and self._unique_count(p) >= self.UNIQUE_TO_WIN:
            return events + self._seven_unique(s, pid)
        return events

    def _stand(self, s, pid, payload) -> list[DomainEvent]:
        validate_payload(payload)
        return self._finish_stand(s, pid)

    def _use_freeze(self, s, pid, payload) -> list[DomainEvent]:
        payload = validate_payload(payload, required={"targetPlayerId": str})
        st: SixSevenState = s.state
        p = s.players[pid]
        card = self._find(p, CardType.FREEZE)
        if card is None:
            raise DomainError(ErrorCode.NO_FREEZE_AVAILABLE)
        target = s.resolve_player(payload["targetPlayerId"])        # INVALID_TARGET
        if target.player_id == pid or st.round_status.get(target.player_id) != RoundStatus.PENDING:
            raise DomainError(ErrorCode.TARGET_NOT_ELIGIBLE)         # self, ya jugó o ya congelado
        p.remove(card.card_id)
        s.deck.discard(card)
        st.round_status[target.player_id] = RoundStatus.FROZEN
        return [DomainEvent(EventName.FROZEN, {"playerId": target.player_id, "byPlayerId": pid})]

    def _use_minus(self, s, pid, payload) -> list[DomainEvent]:
        """Termina el turno: no suma puntos; resta el puntaje calculado al objetivo (puede ser él mismo)."""
        payload = validate_payload(payload, required={"targetPlayerId": str})
        st: SixSevenState = s.state
        p = s.players[pid]
        card = self._find(p, CardType.MINUS)
        if card is None:
            raise DomainError(ErrorCode.NO_MINUS_AVAILABLE)
        target = s.resolve_player(payload["targetPlayerId"])
        score = compute_turn_score(p.hand)
        p.remove(card.card_id)
        s.deck.discard(card)
        st.scores[target.player_id] = max(0, st.scores[target.player_id] - score)
        st.round_points[pid] = 0
        st.round_status[pid] = RoundStatus.STOOD
        events = [DomainEvent(EventName.MINUS_USED, {"byPlayerId": pid, "targetPlayerId": target.player_id})]
        return events + self._next_turn(s)

    # ------------------------------------------------------------------ fin de turno
    def _finish_stand(self, s, pid) -> list[DomainEvent]:
        st: SixSevenState = s.state
        score = compute_turn_score(s.players[pid].hand)   # un Resta sin usar no cuenta (se descarta)
        st.scores[pid] += score
        st.round_points[pid] = score
        st.round_status[pid] = RoundStatus.STOOD
        return [DomainEvent(EventName.PLAYER_STOOD, {"playerId": pid})] + self._next_turn(s)

    def _bust(self, s, pid, dup: Card) -> list[DomainEvent]:
        st: SixSevenState = s.state
        p = s.players[pid]
        s.deck.discard(dup)
        for c in p.hand:
            s.deck.discard(c)
        p.hand = []
        st.round_points[pid] = 0
        st.round_status[pid] = RoundStatus.BUSTED
        events = [DomainEvent(EventName.PLAYER_BUSTED, {"playerId": pid, "card": dup.to_dict()})]
        return events + self._next_turn(s)

    def _seven_unique(self, s, pid) -> list[DomainEvent]:
        st: SixSevenState = s.state
        score = compute_turn_score(s.players[pid].hand) + self.SEVEN_BONUS
        st.scores[pid] += score
        st.round_points[pid] = score
        st.round_status[pid] = RoundStatus.STOOD
        events = [DomainEvent(EventName.SEVEN_UNIQUE, {"playerId": pid})]
        return events + self._end_round(s, via_seven=True)

    # ------------------------------------------------------------------ rondas y turnos
    def _has_pending(self, s) -> bool:
        st: SixSevenState = s.state
        return any(st.round_status.get(pid) == RoundStatus.PENDING for pid in s.turn_order.ids)

    def _next_turn(self, s, include_current: bool = False) -> list[DomainEvent]:
        """Busca el siguiente jugador pendiente; los congelados se saltan. Sin pendientes: fin de ronda."""
        st: SixSevenState = s.state
        events: list[DomainEvent] = []
        while True:
            if not self._has_pending(s):
                return events + self._end_round(s)
            pid = s.turn_order.current if include_current else s.turn_order.advance()
            include_current = False
            status = st.round_status[pid]
            if status == RoundStatus.PENDING:
                st.second_chance_used = False
                return events + [turn_changed(pid)]
            if status == RoundStatus.FROZEN and pid not in st.skipped:
                st.skipped.add(pid)
                events.append(turn_skipped(pid))

    def _start_round(self, s) -> list[DomainEvent]:
        st: SixSevenState = s.state
        s.deck = Deck(build_sixseven_deck(), s.rng)
        for p in s.players.values():
            p.hand = []
        ids = s.turn_order.ids
        st.round_status = {pid: RoundStatus.PENDING for pid in ids}
        st.round_points = {pid: 0 for pid in ids}
        st.skipped, st.second_chance_used = set(), False
        s.turn_order.set_current(ids[st.start_pos % len(ids)])
        events = [DomainEvent(EventName.ROUND_STARTED, {"round": st.round_no})]
        return events + self._next_turn(s, include_current=True)

    def _end_round(self, s, via_seven: bool = False) -> list[DomainEvent]:
        st: SixSevenState = s.state
        bonus_to: list[str] = []
        if not via_seven:
            top = max(st.round_points.values(), default=0)
            if top > 0:
                bonus_to = [pid for pid, pts in st.round_points.items() if pts == top]
                for pid in bonus_to:
                    st.scores[pid] += self.ROUND_BONUS
        events = [DomainEvent(EventName.ROUND_ENDED, {"round": st.round_no, "scores": dict(st.scores),
                                                      "bonusTo": bonus_to})]
        for p in s.players.values():
            for c in p.hand:
                s.deck.discard(c)
            p.hand = []
        ranked = sorted(s.active_ids(), key=lambda pid: -st.scores[pid])
        top_two = [st.scores[pid] for pid in ranked[:2]]
        reached = top_two and top_two[0] >= st.target_points
        tied = len(top_two) == 2 and top_two[0] == top_two[1]
        if reached and not tied:                           # empate en la cima: se juega otra ronda
            return events + [s.finish(self._ranking(s, ranked[0]))]
        st.round_no += 1
        st.start_pos += 1
        return events + self._start_round(s)

    def _on_player_out(self, s, pid, was_current) -> list[DomainEvent]:
        st: SixSevenState = s.state
        st.round_status[pid] = RoundStatus.BUSTED          # fuera de la ronda
        s.turn_order.remove(pid)                           # si era el actual, el turno queda en el siguiente
        events = self._finish_if_last(s)
        if events:
            return events
        if was_current:
            return self._next_turn(s, include_current=True)
        return []

    def _ranking(self, s, winner: Optional[str]) -> list[str]:
        st: SixSevenState = s.state
        ranked = sorted(s.active_ids(), key=lambda pid: -st.scores[pid])
        return ranked + list(reversed(s.out_order))

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _find(p: Player, ctype: CardType) -> Optional[Card]:
        return next((c for c in p.hand if c.type == ctype), None)

    @staticmethod
    def _unique_count(p: Player) -> int:
        return len({c.value for c in p.hand if c.type == CardType.NUMBER})
