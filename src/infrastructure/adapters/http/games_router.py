from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from ....application.commands.create_game import CreateGameInput
from ....domain.shared.game_session import GameMode

router = APIRouter(prefix="/api")


class PlayerIn(BaseModel):
    playerId: str = Field(..., description="Id del jugador (claim `sub` de su JWT). Sin repetir dentro de la partida.")
    username: str = Field(..., description="Nombre visible en la mesa.")


class CreateGameRequest(BaseModel):
    gameId: str = Field(..., description="Id de la partida que asigna el Lobby. Si ya existe, el endpoint no la recrea.")
    mode: GameMode = Field(..., description="Juego: `SOLO`, `SIXSEVEN` o `STOP99`.")
    players: list[PlayerIn] = Field(
        ...,
        description="Jugadores en orden de asiento (el primero abre). Cada juego admite de 2 a 4.")


class CreateGameResponse(BaseModel):
    gameId: str
    mode: str
    players: list[str] = Field(description="playerId de cada jugador, en orden de asiento.")


class ErrorResponse(BaseModel):
    detail: str


@router.post(
    "/games",
    status_code=201,
    tags=["Partidas"],
    summary="Crear e iniciar una partida",
    description=(
        "Crea la partida, la reparte y la deja en curso. Pensado para que lo invoque el Lobby al iniciar una sala.\n\n"
        "Es idempotente: si el `gameId` ya existe, responde `201` igual y no modifica la partida.\n\n"
        "Errores:\n"
        "- `401`: falta `X-Internal-Key` o no coincide con `INTERNAL_API_KEY` (solo si la variable está definida).\n"
        "- `422` (regla de negocio): `playerId` repetidos, cantidad de jugadores fuera del rango del juego, "
        "o modo no registrado. Un cuerpo mal formado también da `422`, con el formato de validación de FastAPI."
    ),
    response_model=CreateGameResponse,
    responses={401: {"model": ErrorResponse, "description": "Clave interna ausente o incorrecta"}},
)
async def create_game(body: CreateGameRequest, request: Request,
                      x_internal_key: Optional[str] = Header(
                          default=None,
                          description="Clave compartida con el Lobby. Obligatoria solo si `INTERNAL_API_KEY` está definida.")):
    c = request.app.state.container
    if c.settings.internal_api_key and x_internal_key != c.settings.internal_api_key:
        raise HTTPException(status_code=401, detail="Solo el Lobby puede crear partidas")
    if len({p.playerId for p in body.players}) != len(body.players):
        raise HTTPException(status_code=422, detail="playerId repetidos")
    try:
        await c.create_game.execute(CreateGameInput(
            body.gameId, body.mode, [(p.playerId, p.username) for p in body.players]))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"gameId": body.gameId, "mode": body.mode.value, "players": [p.playerId for p in body.players]}