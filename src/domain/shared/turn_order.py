class TurnOrder:
    """Orden circular de turnos con dirección (+1 / -1). Solo contiene jugadores en juego."""

    def __init__(self, player_ids: list[str], direction: int = 1, current_index: int = 0):
        if not player_ids:
            raise ValueError("TurnOrder requiere al menos un jugador")
        self._ids = list(player_ids)
        self._dir = direction
        self._i = current_index % len(self._ids)

    @property
    def ids(self) -> list[str]:
        return list(self._ids)

    @property
    def direction(self) -> int:
        return self._dir

    @property
    def current(self) -> str:
        return self._ids[self._i]

    def peek(self, steps: int = 1) -> str:
        """Jugador que quedaría tras `steps` pasos, sin mover el turno."""
        return self._ids[(self._i + self._dir * steps) % len(self._ids)]

    def advance(self, steps: int = 1) -> str:
        self._i = (self._i + self._dir * steps) % len(self._ids)
        return self.current

    def reverse(self) -> int:
        self._dir = -self._dir
        return self._dir

    def set_current(self, player_id: str) -> None:
        self._i = self._ids.index(player_id)

    def remove(self, player_id: str) -> None:
        """Saca a un jugador. Si era el actual, el turno queda en el siguiente según la dirección."""
        pos = self._ids.index(player_id)
        self._ids.pop(pos)
        if not self._ids:
            self._i = 0
        elif pos < self._i:
            self._i -= 1
        elif pos == self._i:
            self._i = self._i % len(self._ids) if self._dir == 1 else (self._i - 1) % len(self._ids)

    def snapshot(self) -> dict:
        return {"ids": list(self._ids), "direction": self._dir, "index": self._i}

    @classmethod
    def from_snapshot(cls, data: dict) -> "TurnOrder":
        return cls(data["ids"], data["direction"], data["index"])
