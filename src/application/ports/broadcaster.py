from abc import ABC, abstractmethod


class Broadcaster(ABC):
    """Envío a las conexiones WebSocket. Si el jugador no está conectado, el adaptador lo ignora."""

    @abstractmethod
    async def send_to(self, game_id: str, player_id: str, message: dict) -> None: ...

    @abstractmethod
    async def broadcast(self, game_id: str, message: dict) -> None: ...