import random
from typing import Optional

from .card import Card


class Deck:
    """Mazo de robo + pila de descarte. Si el mazo se agota, recicla el descarte."""

    def __init__(self, cards: list[Card], rng: Optional[random.Random] = None, shuffle: bool = True):
        self._rng = rng or random.Random()
        self._draw_pile = list(cards)
        self._discard_pile: list[Card] = []
        if shuffle:
            self._rng.shuffle(self._draw_pile)

    @property
    def remaining(self) -> int:
        return len(self._draw_pile)

    def draw(self) -> Optional[Card]:
        if not self._draw_pile:
            self._draw_pile, self._discard_pile = self._discard_pile, []
            self._rng.shuffle(self._draw_pile)
        return self._draw_pile.pop() if self._draw_pile else None

    def draw_many(self, n: int) -> list[Card]:
        cards = []
        for _ in range(n):
            c = self.draw()
            if c is None:
                break
            cards.append(c)
        return cards

    def discard(self, card: Card) -> None:
        self._discard_pile.append(card)

    def snapshot(self) -> dict:
        return {"draw": [c.to_dict() for c in self._draw_pile],
                "discard": [c.to_dict() for c in self._discard_pile]}

    @classmethod
    def from_snapshot(cls, data: dict, rng: random.Random) -> "Deck":
        deck = cls([Card.from_dict(c) for c in data["draw"]], rng, shuffle=False)
        deck._discard_pile = [Card.from_dict(c) for c in data["discard"]]
        return deck
