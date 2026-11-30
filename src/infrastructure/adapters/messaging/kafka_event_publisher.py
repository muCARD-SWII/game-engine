import asyncio
import json
import logging

from aiokafka import AIOKafkaProducer

from ....application.integration_events import topic_for
from ....application.ports.event_publisher import EventPublisher

logger = logging.getLogger(__name__)


def _log_failure(fut: asyncio.Future) -> None:
    if not fut.cancelled() and fut.exception() is not None:
        logger.error("Kafka rechazó un evento: %s", fut.exception())


class KafkaEventPublisher(EventPublisher):
    """Publica eventos de integración. Clave = gameId (orden por partida), JSON UTF-8, at-least-once
    (los consumidores deduplican por `eventId`). Best-effort: si Kafka no responde, la partida sigue."""

    def __init__(self, bootstrap_servers: str, send_timeout: float = 2.0):
        self._producer = AIOKafkaProducer(bootstrap_servers=bootstrap_servers, client_id="game-engine",
                                          acks="all", enable_idempotence=True)
        self._timeout = send_timeout

    async def start(self) -> None:
        await self._producer.start()          # falla al arrancar si Kafka no está disponible

    async def stop(self) -> None:
        await self._producer.stop()           # envía lo pendiente antes de cerrar

    async def publish(self, game_id: str, events: list[dict]) -> None:
        for e in events:
            try:
                fut = await asyncio.wait_for(
                    self._producer.send(topic_for(e["type"]), key=game_id.encode("utf-8"),
                                        value=json.dumps(e, ensure_ascii=False).encode("utf-8"),
                                        headers=[("eventType", e["type"].encode("utf-8"))]),
                    self._timeout)
                fut.add_done_callback(_log_failure)
            except Exception:
                logger.exception("No se pudo publicar %s de la partida %s", e.get("type"), game_id)
                return                         # corta el lote para no publicar fuera de orden