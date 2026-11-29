from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Color(str, Enum):
    RED = "red"
    BLUE = "blue"
    GREEN = "green"
    YELLOW = "yellow"


class CardType(str, Enum):
    NUMBER = "NUMBER"
    # Solo
    SKIP = "SKIP"
    REVERSE = "REVERSE"
    DRAW_TWO = "DRAW_TWO"
    WILD = "WILD"
    WILD_DRAW_FOUR = "WILD_DRAW_FOUR"
    # SixSeven
    SECOND_CHANCE = "SECOND_CHANCE"
    FREEZE = "FREEZE"
    PLUS_N = "PLUS_N"
    TIMES_N = "TIMES_N"
    MINUS = "MINUS"          # carta "-" de SixSeven (resta puntaje a otro jugador)
    # Stop99
    SUBTRACT = "SUBTRACT"    # carta "-n" de Stop99 (resta n a la pila)
    DOUBLE_PLAY = "DOUBLE_PLAY"  # "Bota 2"
    STOP99 = "STOP99"        # carta de relleno


@dataclass(frozen=True)
class Card:
    """Value object inmutable. `card_id` es único por carta física dentro de una partida."""
    card_id: str
    type: CardType
    color: Optional[Color] = None
    value: Optional[int] = None

    @property
    def is_wild(self) -> bool:
        return self.type in (CardType.WILD, CardType.WILD_DRAW_FOUR)

    def to_dict(self) -> dict:
        d = {
            "cardId": self.card_id,
            "color": self.color.value if self.color else None,
            "type": self.type.value,
        }
        if self.value is not None:
            d["value"] = self.value
        return d
    @classmethod
    def from_dict(cls, d: dict) -> "Card":
        return cls(d["cardId"], CardType(d["type"]),
                   Color(d["color"]) if d.get("color") else None, d.get("value"))
