from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from .card import Card
from .errors import DomainError, ErrorCode


class PlayerStatus(str, Enum):
    ACTIVE = "ACTIVE"
    ELIMINATED = "ELIMINATED"
    LEFT = "LEFT"


@dataclass
class Player:
    player_id: str
    username: str
    hand: list[Card] = field(default_factory=list)
    status: PlayerStatus = PlayerStatus.ACTIVE

    def find_card(self, card_id: str) -> Optional[Card]:
        return next((c for c in self.hand if c.card_id == card_id), None)

    def get_card(self, card_id: str) -> Card:
        card = self.find_card(card_id)
        if card is None:
            raise DomainError(ErrorCode.CARD_NOT_IN_HAND, card_id)
        return card

    def add(self, card: Card) -> None:
        self.hand.append(card)

    def remove(self, card_id: str) -> Card:
        card = self.get_card(card_id)
        self.hand.remove(card)
        return card
