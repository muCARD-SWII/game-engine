import logging

from ...application.commands.create_game import CreateGame
from ...application.commands.execute_game_command import ExecuteGameCommand
from ...application.commands.notify_connection import NotifyConnection
from ...application.commands.send_chat import SendChat
from ...application.game_locks import GameLocks
from ...application.ports.event_publisher import EventPublisher
from ...application.ports.game_repository import GameRepository
from ...application.ports.token_verifier import TokenVerifier
from ...application.queries.get_player_view import GetPlayerView
from ...domain.registry import build_default_registry
from ..adapters.messaging.null_event_publisher import NullEventPublisher
from ..adapters.persistence.in_memory_game_repository import InMemoryGameRepository
from ..adapters.persistence.mongo_game_repository import MongoGameRepository
from ..adapters.security.dev_token_verifier import DevTokenVerifier
from ..adapters.websocket.connection_manager import ConnectionManager
from .settings import Settings

logger = logging.getLogger(__name__)


class Container:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._mongo = None
        self._kafka = None
        self.registry = build_default_registry()
        self.repository = self._build_repository(settings)
        self.publisher = self._build_publisher(settings)
        self.connections = ConnectionManager()
        self.token_verifier = self._build_verifier(settings)
        locks = GameLocks()

        self.create_game = CreateGame(self.repository, self.registry, self.publisher)
        self.execute_command = ExecuteGameCommand(
            self.repository, self.registry, self.connections, self.publisher, locks)
        self.get_player_view = GetPlayerView(self.repository, self.registry)
        self.send_chat = SendChat(self.repository, self.connections, locks)
        self.notify_connection = NotifyConnection(self.repository, self.connections, locks)

    async def start(self) -> None:
        if self._mongo is not None:
            await self._mongo.admin.command("ping")      # falla rápido si Mongo no responde
            await self.repository.ensure_indexes()
        if self._kafka is not None:
            await self._kafka.start()                    # falla rápido si Kafka no responde

    async def close(self) -> None:
        if self._kafka is not None:
            await self._kafka.stop()
        if self._mongo is not None:
            await self._mongo.close()

    def _build_repository(self, settings: Settings) -> GameRepository:
        if settings.persistence == "mongo":
            from pymongo import AsyncMongoClient
            self._mongo = AsyncMongoClient(settings.mongo_uri, serverSelectionTimeoutMS=5000)
            return MongoGameRepository(self._mongo[settings.mongo_db]["games"])
        return InMemoryGameRepository()

    def _build_publisher(self, settings: Settings) -> EventPublisher:
        if settings.messaging == "kafka":
            from ..adapters.messaging.kafka_event_publisher import KafkaEventPublisher
            self._kafka = KafkaEventPublisher(settings.kafka_bootstrap_servers)
            return self._kafka
        return NullEventPublisher()

    @staticmethod
    def _build_verifier(settings: Settings) -> TokenVerifier:
        if settings.auth_mode == "jwt":
            if not settings.jwks_url or not settings.jwt_issuer:
                raise RuntimeError("AUTH_MODE=jwt requiere JWKS_URL y JWT_ISSUER")
            from ..adapters.security.jwt_token_verifier import JwtTokenVerifier
            return JwtTokenVerifier(settings.jwks_url, settings.jwt_issuer, settings.jwt_audience)
        if settings.auth_mode != "dev":
            raise RuntimeError(f"AUTH_MODE desconocido: {settings.auth_mode!r} (usar dev | jwt)")
        logger.warning("AUTH_MODE=dev: se aceptan tokens 'dev:<playerId>' SIN seguridad. No usar en producción.")
        return DevTokenVerifier()