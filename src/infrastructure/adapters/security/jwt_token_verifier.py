import asyncio
from typing import Optional

import jwt
from jwt import PyJWKClient

from ....application.ports.token_verifier import AuthenticatedUser, TokenVerifier
from ....domain.shared.errors import DomainError, ErrorCode


class JwtTokenVerifier(TokenVerifier):
    def __init__(self, jwks_url: str, issuer: str):
        self._jwks = PyJWKClient(jwks_url, cache_keys=True)
        self._issuer = issuer

    async def verify(self, token: Optional[str]) -> AuthenticatedUser:
        if not token:
            raise DomainError(ErrorCode.UNAUTHENTICATED, "falta el token")
        try:
            key = await asyncio.to_thread(self._jwks.get_signing_key_from_jwt, token)
            claims = jwt.decode(token, key.key, algorithms=["RS256"], issuer=self._issuer,
                                options={"require": ["exp", "sub", "iss"], "verify_aud": False})
        except jwt.PyJWTError as e:
            raise DomainError(ErrorCode.UNAUTHENTICATED, str(e))
        return AuthenticatedUser(str(claims["sub"]), str(claims.get("nickname") or claims["sub"]))