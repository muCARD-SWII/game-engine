import json
import logging
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ....application.commands.execute_game_command import ExecuteGameCommandInput
from ....application.envelopes import error_envelope
from ....domain.shared.actions import Action
from ....domain.shared.errors import DomainError, ErrorCode
from ....domain.shared.payload import validate_payload
from .rate_limiter import RateLimiter

router = APIRouter()
logger = logging.getLogger(__name__)

_CLOSE_CODES = {ErrorCode.UNAUTHENTICATED: 4401, ErrorCode.NOT_IN_GAME: 4403, ErrorCode.ROOM_NOT_FOUND: 4404}


def _parse(raw: str) -> dict:
    try:
        msg = json.loads(raw)
    except json.JSONDecodeError:
        raise DomainError(ErrorCode.MALFORMED_MESSAGE, "JSON inválido")
    if (not isinstance(msg, dict) or msg.get("type") not in ("command", "chat")
            or not isinstance(msg.get("commandId"), str)
            or (msg["type"] == "command" and not isinstance(msg.get("action"), str))):
        raise DomainError(ErrorCode.MALFORMED_MESSAGE, "faltan campos del envelope (type, commandId, action)")
    return msg


@router.websocket("/ws/games/{game_id}")
async def game_socket(websocket: WebSocket, game_id: str, token: Optional[str] = None):
    c = websocket.app.state.container
    await websocket.accept()

    # 1) Autenticación y pertenencia a la partida
    try:
        user = await c.token_verifier.verify(token)
        initial_view = await c.get_player_view.execute(game_id, user.player_id)
    except DomainError as e:
        await websocket.send_json(error_envelope(None, e))
        await websocket.close(code=_CLOSE_CODES.get(e.code, 4400))
        return
    player_id = user.player_id

    # 2) Registro de la conexión + vista inicial
    is_reconnect = await c.connections.connect(game_id, player_id, websocket)
    await websocket.send_json(initial_view)
    if is_reconnect:
        await c.notify_connection.execute(game_id, player_id, connected=True)

    # 3) Loop de mensajes
    limiter = RateLimiter()
    try:
        while True:
            raw = await websocket.receive_text()
            command_id = None
            try:
                if not limiter.allow():
                    raise DomainError(ErrorCode.RATE_LIMITED)
                msg = _parse(raw)
                command_id = msg["commandId"]
                if msg["type"] == "chat":
                    await c.send_chat.execute(game_id, player_id, command_id, msg.get("text"))
                elif msg["action"] == Action.RESYNC:
                    payload = validate_payload(msg.get("payload"), required={"lastSequence": int})
                    await websocket.send_json(await c.get_player_view.execute(
                        game_id, player_id, ack_command_id=command_id, last_sequence=payload["lastSequence"]))
                else:
                    await c.execute_command.execute(ExecuteGameCommandInput(
                        game_id, player_id, command_id, msg["action"], msg.get("payload", {})))
                    if msg["action"] == Action.LEAVE_GAME:      # el servidor corta la conexión
                        await websocket.close(code=1000)
                        return
            except DomainError as e:
                await websocket.send_json(error_envelope(command_id, e))
            except WebSocketDisconnect:
                raise
            except Exception:
                logger.exception("Error inesperado en partida %s", game_id)
                await websocket.send_json(error_envelope(command_id, DomainError(ErrorCode.INTERNAL_ERROR)))
    except WebSocketDisconnect:
        pass
    finally:
        if c.connections.disconnect(game_id, player_id, websocket):
            try:
                await c.notify_connection.execute(game_id, player_id, connected=False)
            except Exception:
                logger.exception("No se pudo notificar la desconexión")