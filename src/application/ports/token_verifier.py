from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class AuthenticatedUser:
    player_id: str   # claim `sub`: debe coincidir con el playerId que manda el Lobby al crear la partida
    nickname: str


class TokenVerifier(ABC):
    @abstractmethod
    async def verify(self, token: Optional[str]) -> AuthenticatedUser:
        """Lanza DomainError(UNAUTHENTICATED) si el token falta o es inválido."""