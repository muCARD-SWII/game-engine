from dataclasses import dataclass, field
from enum import Enum


class RoundStatus(str, Enum):
    PENDING = "PENDING"   # aún no juega su turno en esta ronda
    STOOD = "STOOD"       # terminó su turno (se plantó, usó Resta o llegó a 7 únicas)
    FROZEN = "FROZEN"     # congelado: pierde su turno en esta ronda
    BUSTED = "BUSTED"     # sacó repetida: 0 puntos esta ronda


@dataclass
class SixSevenState:
    target_points: int
    scores: dict[str, int]                                   # puntaje global
    round_status: dict[str, RoundStatus] = field(default_factory=dict)
    round_points: dict[str, int] = field(default_factory=dict)  # puntos ganados en la ronda
    round_no: int = 1
    start_pos: int = 0                                       # rota quién abre cada ronda
    second_chance_used: bool = False                         # una vez por turno
    skipped: set[str] = field(default_factory=set)           # congelados ya anunciados (TURN_SKIPPED)
