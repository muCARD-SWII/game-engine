from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

from ...domain.shared.game_session import GameSession


@dataclass
class GameRecord:
    session: GameSession
    sequence: int = 0
    processed_commands: dict[str, str] = field(default_factory=dict)  # commandId -> huella (action+payload)


class GameRepository(ABC):
    @abstractmethod
    async def get(self, game_id: str) -> Optional[GameRecord]: ...

    @abstractmethod
    async def save(self, record: GameRecord) -> None:
        """Un snapshot por comando aceptado (no por carta)."""