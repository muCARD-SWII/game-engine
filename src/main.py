from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from .infrastructure.adapters.http.games_router import router as games_router
from .infrastructure.adapters.websocket.game_socket import router as ws_router
from .infrastructure.config.container import Container
from .infrastructure.config.settings import Settings

APP_DESCRIPTION = """
Motor de juego de muCARD: mantiene el estado autoritativo de cada partida (**Solo**, **SixSeven** y **Stop99**).

Esta documentación cubre los endpoints HTTP. Las partidas en tiempo real van por **WebSocket** en
`/ws/games/{gameId}?token=<token>`; OpenAPI no describe WebSockets, así que el protocolo de mensajes
está en el README del repositorio.
"""

OPENAPI_TAGS = [
    {"name": "Partidas", "description": "Creación de partidas. Pensado para que la invoque el Lobby, no el cliente final."},
    {"name": "Sistema", "description": "Estado del servicio y métricas para Prometheus."},
]


class HealthResponse(BaseModel):
    status: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    container = Container(Settings.from_env())
    await container.start()
    app.state.container = container
    yield
    await container.close()


app = FastAPI(
    title="muCARD Game Engine",
    description=APP_DESCRIPTION,
    version="0.1.0",
    openapi_tags=OPENAPI_TAGS,
    lifespan=lifespan,
)
app.include_router(games_router)
app.include_router(ws_router)


@app.get(
    "/health",
    tags=["Sistema"],
    summary="Estado del servicio",
    description="Responde `200` mientras el proceso está levantado. Lo usa el healthcheck de Docker.",
    response_model=HealthResponse,
)
async def health():
    return {"status": "ok"}


@app.get(
    "/metrics",
    tags=["Sistema"],
    summary="Métricas Prometheus",
    description=("Formato de texto de Prometheus. Este servicio no define métricas propias: "
                 "expone las del proceso y del runtime de Python de `prometheus_client`."),
    responses={200: {"content": {"text/plain": {}}, "description": "Métricas en formato Prometheus"}},
)
async def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
