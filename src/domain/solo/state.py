from dataclasses import dataclass
from typing import Optional

from ..shared.card import Card, Color


class SoloMode:
    DRAWN = "DRAWN"                  # ya robó este turno (puede jugar la robada o pasar)
    SOLO_PENDING = "SOLO_PENDING"    # jugó y le queda 1 carta: debe cantar ¡SOLO! (o pasar con penalización)


@dataclass
class SoloState:
    top_card: Card
    current_color: Color
    drawn: bool = False
    drawn_card_id: Optional[str] = None   # solo si la robada es jugable
    solo_pending: bool = False
    advance_steps: int = 1                # 2 si el siguiente pierde su turno (skip, +2, +4)
