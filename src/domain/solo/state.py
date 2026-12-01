from dataclasses import dataclass
from typing import Optional

from ..shared.card import Card, Color


class SoloMode:
    DRAWN = "DRAWN"                  # ya robó este turno (puede jugar la robada o pasar)


@dataclass
class SoloState:
    top_card: Card
    current_color: Color
    drawn: bool = False
    drawn_card_id: Optional[str] = None   # solo si la robada es jugable
    solo_precalled: bool = False          # de turno: cantó con 2 cartas, antes de jugar
    solo_exposed: Optional[str] = None    # de partida: quedó con 1 carta sin haber cantado
    advance_steps: int = 1                # 2 si el siguiente pierde su turno (skip, +2, +4)