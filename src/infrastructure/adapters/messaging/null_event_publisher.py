import logging

from ....application.ports.event_publisher import EventPublisher

logger = logging.getLogger(__name__)


class NullEventPublisher(EventPublisher):
    async def publish(self, game_id: str, events: list[dict]) -> None:
        for e in events:
            logger.debug("[kafka simulado] %s %s", e["type"], e["eventId"])