from typing import Optional

from ....application.ports.token_verifier import AuthenticatedUser, TokenVerifier
from ....domain.shared.errors import DomainError, ErrorCode


class DevTokenVerifier(TokenVerifier):
    """NO usar en producción. Formato: dev:<playerId>[:<nickname>]"""

    async def verify(self, token: Optional[str]) -> AuthenticatedUser:
        if not token or not token.startswith("dev:"):
            raise DomainError(ErrorCode.UNAUTHENTICATED, "token dev inválido (dev:<playerId>[:<nickname>])")
        player_id, _, nickname = token[4:].partition(":")
        if not player_id:
            raise DomainError(ErrorCode.UNAUTHENTICATED, "falta playerId")
        return AuthenticatedUser(player_id, nickname or player_id)