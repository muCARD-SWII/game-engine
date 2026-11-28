from dataclasses import dataclass


@dataclass
class Stop99State:
    total: int = 0
    plays_remaining: int = 1   # cartas que el jugador actual aún debe jugar en este turno (1 o 2)
    next_plays: int = 1        # cartas que deberá jugar el SIGUIENTE jugador (2 si se jugó Bota 2)
