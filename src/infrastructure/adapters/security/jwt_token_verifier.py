import asyncio
import logging
from typing import Optional

import jwt
from jwt import PyJWKClient

from ....application.ports.token_verifier import AuthenticatedUser, TokenVerifier
from ....domain.shared.errors import DomainError, ErrorCode

logger = logging.getLogger(__name__)


class JwtTokenVerifier(TokenVerifier):
    """Valida JWT RS256 emitidos por Identity usando su JWKS (/.well-known/jwks.json).

    Contrato (README de auth-engine_service): alg=RS256, iss=mucard-identity,
    aud=mucard-api, sub=userId, y el `kid` del header debe existir en el JWKS.
    """

    def __init__(self, jwks_url: str, issuer: str, audience: Optional[str] = None,
                 leeway_seconds: int = 30):
        # lifespan: refresca el JWKS cada 5 min (útil si Identity rota la clave);
        # si llega un `kid` desconocido, PyJWKClient vuelve a pedir el JWKS.
        self._jwks = PyJWKClient(jwks_url, cache_keys=True, lifespan=300, timeout=5)
        self._issuer = issuer
        self._audience = audience or None
        self._leeway = leeway_seconds

    async def verify(self, token: Optional[str]) -> AuthenticatedUser:
        if not token:
            raise DomainError(ErrorCode.UNAUTHENTICATED, "falta el token")
        if token.startswith("dev:"):
            raise DomainError(ErrorCode.UNAUTHENTICATED,
                              "se recibió un token dev pero el Game Engine está en AUTH_MODE=jwt "
                              "(en el frontend usar VITE_GAME_AUTH_MODE=jwt)")
        try:
            key = await asyncio.to_thread(self._jwks.get_signing_key_from_jwt, token)
            claims = jwt.decode(
                token, key.key, algorithms=["RS256"],
                issuer=self._issuer,
                audience=self._audience,
                leeway=self._leeway,
                options={"require": ["exp", "sub", "iss"], "verify_aud": self._audience is not None},
            )
        except jwt.PyJWKClientConnectionError as e:
            logger.error("No se pudo obtener el JWKS de Identity: %s", e)
            raise DomainError(ErrorCode.UNAUTHENTICATED, "no se pudo validar el token (JWKS no disponible)")
        except jwt.PyJWTError as e:
            logger.info("Token JWT rechazado: %s", e)
            raise DomainError(ErrorCode.UNAUTHENTICATED, f"token inválido: {e}")
        return AuthenticatedUser(str(claims["sub"]), str(claims.get("nickname") or claims["sub"]))
