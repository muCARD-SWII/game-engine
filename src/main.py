from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .infrastructure.adapters.http.games_router import router as games_router
from .infrastructure.adapters.websocket.game_socket import router as ws_router
from .infrastructure.config.container import Container
from .infrastructure.config.settings import Settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    container = Container(Settings.from_env())
    await container.start()
    app.state.container = container
    yield
    await container.close()


app = FastAPI(title="muCARD Game Engine", lifespan=lifespan)
app.include_router(games_router)
app.include_router(ws_router)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
