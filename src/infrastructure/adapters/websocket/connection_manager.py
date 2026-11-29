import logging

from fastapi import WebSocket

from ....application.ports.broadcaster import Broadcaster

logger = logging.getLogger(__name__)


class ConnectionManager(Broadcaster):
    def __init__(self) -> None:
        self._conns: dict[str, dict[str, WebSocket]] = {}
        self._seen: set[tuple[str, str]] = set()

    async def connect(self, game_id: str, player_id: str, ws: WebSocket) -> bool:
        """Registra una conexión ya aceptada. Devuelve True si es una reconexión.
        Si el jugador ya tenía otra conexión abierta, la cierra (código 4409)."""
        room = self._conns.setdefault(game_id, {})
        old = room.get(player_id)
        room[player_id] = ws
        key = (game_id, player_id)
        reconnect = key in self._seen
        self._seen.add(key)
        if old is not None:
            try:
                await old.close(code=4409)
            except Exception:
                pass
        return reconnect

    def disconnect(self, game_id: str, player_id: str, ws: WebSocket) -> bool:
        """Quita la conexión solo si sigue siendo la vigente. True si la quitó."""
        room = self._conns.get(game_id)
        if room is not None and room.get(player_id) is ws:
            del room[player_id]
            if not room:
                del self._conns[game_id]
            return True
        return False

    async def send_to(self, game_id: str, player_id: str, message: dict) -> None:
        ws = self._conns.get(game_id, {}).get(player_id)
        if ws is not None:
            await self._send(ws, message, player_id)

    async def broadcast(self, game_id: str, message: dict) -> None:
        for pid, ws in list(self._conns.get(game_id, {}).items()):
            await self._send(ws, message, pid)

    @staticmethod
    async def _send(ws: WebSocket, message: dict, player_id: str) -> None:
        try:
            await ws.send_json(message)
        except Exception:      # conexión rota: el loop de lectura detecta el cierre y limpia
            logger.debug("No se pudo enviar a %s", player_id)