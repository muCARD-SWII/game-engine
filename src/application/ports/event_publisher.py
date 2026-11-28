from abc import ABC, abstractmethod


class EventPublisher(ABC):
    """Eventos de integración hacia Kafka (clave de partición = gameId)."""

    @abstractmethod
    async def publish(self, game_id: str, events: list[dict]) -> None: ...