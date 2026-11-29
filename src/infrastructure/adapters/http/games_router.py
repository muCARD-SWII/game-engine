from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel

from ....application.commands.create_game import CreateGameInput
from ....domain.shared.game_session import GameMode

router = APIRouter(prefix="/api")


class PlayerIn(BaseModel):
    playerId: str
    username: str


class CreateGameRequest(BaseModel):
    gameId: str
    mode: GameMode
    players: list[PlayerIn]


@router.post("/games", status_code=201)
async def create_game(body: CreateGameRequest, request: Request,
                      x_internal_key: Optional[str] = Header(default=None)):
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