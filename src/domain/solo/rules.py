from ..shared.actions import Action
from ..shared.card import Card, CardType, Color
from ..shared.deck import Deck
from ..shared.errors import DomainError, ErrorCode
from ..shared.events import (DomainEvent, EventName, card_drawn, card_played, direction_changed,
                             solo_caught, turn_changed, turn_skipped)
from ..shared.game_rules import GameRules, Handler, PlayerMode
from ..shared.game_session import GameMode, GameSession
from ..shared.payload import validate_payload
from .deck import build_solo_deck
from .state import SoloMode, SoloState


class SoloRules(GameRules):
    mode = GameMode.SOLO
    min_players = 2          # la regla dice 3; el plan habla de 2-4 cuentas. Cambiar a (3, 3) si se exige.
    max_players = 4
    HAND_SIZE = 7
    SOLO_PENALTY = 2
    RESTRICT_DRAW_FOUR = False   # True activa DRAW_FOUR_NOT_ALLOWED (regla opcional del protocolo)
    OUT_OF_TURN_ACTIONS = frozenset({Action.CALL_SOLO})   # los rivales pueden pillar fuera de turno

    # ------------------------------------------------------------------ configuración
    def _setup(self, s: GameSession) -> list[DomainEvent]:
        s.deck = Deck(build_solo_deck(), s.rng)
        for p in s.players.values():
            p.hand = s.deck.draw_many(self.HAND_SIZE)
        top = s.deck.draw()
        color = top.color or s.rng.choice(list(Color))     # comodín inicial: color al azar
        s.state = SoloState(top_card=top, current_color=color)
        return [turn_changed(s.current_player_id)]

    def _handlers(self) -> dict[str, Handler]:
        return {Action.DRAW_CARD: self._draw, Action.PLAY_CARD: self._play,
                Action.PASS_TURN: self._pass, Action.CALL_SOLO: self._call_solo}

    def _active_mode(self, s: GameSession, pid: str) -> str:
        if s.current_player_id != pid:
            return PlayerMode.WAITING
        return SoloMode.DRAWN if s.state.drawn else PlayerMode.IN_TURN

    def allowed_actions(self, mode: str) -> set[str]:
        turn = {Action.DRAW_CARD, Action.PLAY_CARD, Action.PASS_TURN, Action.CALL_SOLO}
        return {PlayerMode.IN_TURN: turn, SoloMode.DRAWN: turn,
                PlayerMode.WAITING: {Action.CALL_SOLO}}.get(mode, set())

    def table_view(self, s: GameSession) -> dict:
        st: SoloState = s.state
        return {"players": self._players_public(s), "currentTurn": s.current_player_id,
                "direction": s.turn_order.direction, "topCard": st.top_card.to_dict(),
                "currentColor": st.current_color.value, "drawnThisTurn": st.drawn,
                "soloExposed": st.solo_exposed, "soloPrecalled": st.solo_precalled}

    # ------------------------------------------------------------------ comandos
    def _draw(self, s, pid, payload) -> list[DomainEvent]:
        validate_payload(payload)
        st: SoloState = s.state
        if st.drawn:
            raise DomainError(ErrorCode.ALREADY_DRAWN)
        st.solo_exposed = None                 # el siguiente jugador ya actuó: se cierra la ventana
        card = s.deck.draw()
        st.drawn = True
        if card is None:                       # mazo y descarte agotados: el turno pasa
            return self._end_turn(s)
        s.players[pid].add(card)
        events = [card_drawn(pid)]
        if self._is_playable(card, st):
            st.drawn_card_id = card.card_id    # puede jugarla ahora o pasar
            return events
        return events + self._end_turn(s)      # no jugable: la conserva y pasa el turno

    def _play(self, s, pid, payload) -> list[DomainEvent]:
        payload = validate_payload(payload, required={"cardId": str}, optional={"chosenColor": str})
        st: SoloState = s.state
        p = s.players[pid]
        card = p.get_card(payload["cardId"])
        if st.drawn and card.card_id != st.drawn_card_id:
            raise DomainError(ErrorCode.ONLY_DRAWN_CARD_PLAYABLE)
        raw = payload.get("chosenColor")
        chosen = None
        if card.is_wild:
            if raw is None:
                raise DomainError(ErrorCode.COLOR_REQUIRED)
            try:
                chosen = Color(raw)
            except ValueError:
                raise DomainError(ErrorCode.INVALID_COLOR, raw)
        elif raw is not None:
            raise DomainError(ErrorCode.COLOR_NOT_ALLOWED)
        if not self._is_playable(card, st):
            raise DomainError(ErrorCode.CARD_NOT_PLAYABLE)
        if (card.type == CardType.WILD_DRAW_FOUR and self.RESTRICT_DRAW_FOUR
                and any(c.color == st.current_color for c in p.hand)):
            raise DomainError(ErrorCode.DRAW_FOUR_NOT_ALLOWED)

        # ---- validado: a partir de aquí se muta
        st.solo_exposed = None                 # cierra la ventana del jugador anterior
        p.remove(card.card_id)
        s.deck.discard(st.top_card)
        st.top_card = card
        st.current_color = chosen or card.color
        events = [card_played(pid, card)]
        if card.is_wild:
            events.append(DomainEvent(EventName.COLOR_CHANGED, {"playerId": pid, "color": chosen.value}))
        if not p.hand:                                     # última carta: gana de inmediato
            return events + [s.finish(self._ranking(s, pid))]

        steps, victim = 1, s.turn_order.peek()
        if card.type == CardType.REVERSE:
            events.append(direction_changed(s.turn_order.reverse()))
        elif card.type == CardType.SKIP:
            events.append(turn_skipped(victim)); steps = 2
        elif card.type in (CardType.DRAW_TWO, CardType.WILD_DRAW_FOUR):
            n = 2 if card.type == CardType.DRAW_TWO else 4
            events += self._force_draw(s, victim, n)
            events.append(turn_skipped(victim)); steps = 2
        st.advance_steps = steps
        if len(p.hand) == 1 and not st.solo_precalled:     # quedó con 1 sin cantar: ventana abierta
            st.solo_exposed = pid
        return events + self._end_turn(s)                  # el turno siempre termina normal

    def _pass(self, s, pid, payload) -> list[DomainEvent]:
        validate_payload(payload)
        st: SoloState = s.state
        if not st.drawn:
            raise DomainError(ErrorCode.MUST_DRAW_BEFORE_PASS)
        st.solo_exposed = None
        return self._end_turn(s)

    def _call_solo(self, s, pid, payload) -> list[DomainEvent]:
        """Se resuelve sin importar de quién es el turno; el primero en procesarse gana (GameLocks)."""
        validate_payload(payload)
        st: SoloState = s.state
        if st.solo_exposed == pid:                         # se salva a sí mismo
            st.solo_exposed = None
            return [DomainEvent(EventName.SOLO, {"playerId": pid})]
        if st.solo_exposed:                                # otro lo pilla
            victim, st.solo_exposed = st.solo_exposed, None
            return [solo_caught(victim, pid)] + self._force_draw(s, victim, self.SOLO_PENALTY)
        if (s.current_player_id == pid and len(s.players[pid].hand) == 2
                and not st.solo_precalled):                # canto previo: nadie más puede pillarlo
            st.solo_precalled = True
            return [DomainEvent(EventName.SOLO, {"playerId": pid, "early": True})]
        raise DomainError(ErrorCode.SOLO_NOT_APPLICABLE)

    # ------------------------------------------------------------------ internos
    def _is_playable(self, card: Card, st: SoloState) -> bool:
        if card.is_wild or card.color == st.current_color:
            return True
        top = st.top_card
        if card.type == CardType.NUMBER:
            return top.type == CardType.NUMBER and card.value == top.value
        return card.type == top.type            # mismo símbolo (salto sobre salto, etc.)

    def _force_draw(self, s, victim: str, n: int) -> list[DomainEvent]:
        cards = s.deck.draw_many(n)
        s.players[victim].hand.extend(cards)
        return [card_drawn(victim) for _ in cards]

    def _reset_turn(self, st: SoloState) -> int:
        steps = st.advance_steps
        st.drawn, st.drawn_card_id, st.solo_precalled, st.advance_steps = False, None, False, 1
        return steps

    def _end_turn(self, s) -> list[DomainEvent]:
        steps = self._reset_turn(s.state)
        return [turn_changed(s.turn_order.advance(steps))]

    def _on_player_out(self, s, pid, was_current) -> list[DomainEvent]:
        if s.state.solo_exposed == pid:
            s.state.solo_exposed = None
        s.turn_order.remove(pid)
        events = self._finish_if_last(s)
        if events:
            return events
        if was_current:
            self._reset_turn(s.state)
            return [turn_changed(s.current_player_id)]
        return []