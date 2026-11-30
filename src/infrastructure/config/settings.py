import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    auth_mode: str = "dev"          # dev | jwt
    jwks_url: str = ""
    jwt_issuer: str = "mucard-identity"
    jwt_audience: str = "mucard-api"   # vacío = no valida `aud`
    internal_api_key: str = ""      # vacío = sin protección (solo desarrollo)
    persistence: str = "memory"     # memory | mongo
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "mucard_game"
    messaging: str = "null"         # null | kafka
    kafka_bootstrap_servers: str = "localhost:29092"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(auth_mode=os.getenv("AUTH_MODE", "dev"),
                   jwks_url=os.getenv("JWKS_URL", ""),
                   jwt_issuer=os.getenv("JWT_ISSUER", "mucard-identity"),
                   jwt_audience=os.getenv("JWT_AUDIENCE", "mucard-api"),
                   internal_api_key=os.getenv("INTERNAL_API_KEY", ""),
                   persistence=os.getenv("PERSISTENCE", "memory"),
                   mongo_uri=os.getenv("MONGO_URI", "mongodb://localhost:27017"),
                   mongo_db=os.getenv("MONGO_DB", "mucard_game"),
                   messaging=os.getenv("MESSAGING", "null"),
                   kafka_bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:29092"))