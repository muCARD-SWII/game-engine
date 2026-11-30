# muCARD — Game Engine

Servicio de juegos de cartas en tiempo real de muCARD. Mantiene el estado autoritativo de cada partida
y se comunica con los clientes por WebSocket. Juegos: **Solo**, **SixSeven** y **Stop99**.

- Python + FastAPI, MongoDB, WebSocket, Kafka (pendiente)
- Arquitectura hexagonal con DDD
- Los comandos de los jugadores se validan en el dominio; el servidor es la única fuente de verdad

> Estado actual: dominio de los 3 juegos, capa de aplicación, WebSocket, persistencia en Mongo.
> La autenticación usa el JWT RS256 de Identity validado contra su JWKS (`AUTH_MODE=jwt`).
> El token de desarrollo (`AUTH_MODE=dev`) queda solo para pruebas sin Identity.

## Estructura

```
src/
├── main.py                         # app FastAPI, routers, /health, /metrics
├── domain/                         # reglas puras, sin dependencias externas
│   ├── shared/                     # Card, Deck, Player, TurnOrder, GameSession, GameRules, errores, eventos
│   ├── solo/  sixseven/  stop99/   # reglas, estado y baraja de cada juego
│   └── registry.py                 # GameMode -> GameRules
├── application/
│   ├── commands/                   # CreateGame, ExecuteGameCommand, SendChat, NotifyConnection
│   ├── queries/                    # GetPlayerView
│   ├── ports/                      # GameRepository, Broadcaster, EventPublisher, TokenVerifier
│   ├── envelopes.py                # mensajes de salida (event, view, error)
│   └── integration_events.py       # eventos de dominio -> eventos de integración (Kafka)
└── infrastructure/
    ├── config/                     # settings (env) y container (inyección de dependencias)
    └── adapters/
        ├── websocket/              # endpoint WS, ConnectionManager, rate limiter
        ├── http/                   # POST /api/games
        ├── persistence/            # repositorio en memoria y Mongo, serializador
        ├── security/               # verificador de token dev y JWT RS256
        └── messaging/              # publicador a Kafka (simulado por ahora)
```

## Requisitos

- Python 3.10 o superior (probado con 3.14)
- Docker (para MongoDB)

`requirements.txt`:
```
fastapi
uvicorn[standard]
PyJWT[crypto]>=2.10
prometheus-client
pymongo>=4.13
```

## Cómo iniciar

```powershell
# 1. Entorno virtual e instalación (PowerShell)
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Infraestructura (solo lo necesario para el Game Engine)
docker compose up -d mongo mongo-express

# 3. Variables de entorno: copiar .env.example a .env y ajustar (ver tabla)

# 4. Levantar el servicio
uvicorn src.main:app --reload --port 8000 --env-file .env
```

- Swagger (solo endpoints HTTP): http://localhost:8000/docs
- Mongo Express (ver partidas): http://localhost:8081 → base `mucard_game` → colección `games`

### Variables de entorno

| Variable | Valores | Por defecto | Descripción |
|---|---|---|---|
| `PERSISTENCE` | `memory` \| `mongo` | `memory` | `memory` pierde las partidas al reiniciar |
| `MONGO_URI` | URI | `mongodb://localhost:27017` | Ej: `mongodb://mucard:mucard_dev@localhost:27017/?authSource=admin` |
| `MONGO_DB` | texto | `mucard_game` | Base de datos |
| `AUTH_MODE` | `dev` \| `jwt` | `dev` | `jwt` valida el JWT de Identity. `dev` acepta `dev:<playerId>[:<nickname>]` (NO usar en producción). Debe coincidir con `VITE_GAME_AUTH_MODE` del frontend |
| `JWKS_URL` | URL | — | JWKS de Identity, p. ej. `http://localhost:3001/.well-known/jwks.json` (obligatorio con `jwt`) |
| `JWT_ISSUER` | texto | `mucard-identity` | Valor esperado del claim `iss` |
| `JWT_AUDIENCE` | texto | `mucard-api` | Valor esperado del claim `aud` (vacío = no se valida) |
| `INTERNAL_API_KEY` | texto | vacío | Si se define, `POST /api/games` exige el header `X-Internal-Key` |

No suba `.env` al repositorio; suba un `.env.example` sin secretos.

## API HTTP

### `POST /api/games`
Lo invoca el Lobby (no el cliente final). Crea e inicia la partida. Es idempotente: si el `gameId` ya existe, no la recrea.

Header opcional: `X-Internal-Key: <INTERNAL_API_KEY>`

```json
{
  "gameId": "g1",
  "mode": "SOLO",
  "players": [
    {"playerId": "p1", "username": "Ana"},
    {"playerId": "p2", "username": "Diego"},
    {"playerId": "p3", "username": "Luis"}
  ]
}
```

Respuesta `201`:
```json
{"gameId": "g1", "mode": "SOLO", "players": ["p1", "p2", "p3"]}
```

| Código | Cuándo |
|---|---|
| 401 | Falta o es incorrecto `X-Internal-Key` |
| 422 | JSON inválido, `mode` desconocido, `playerId` repetidos o cantidad de jugadores no permitida (2–4) |

`mode`: `SOLO`, `SIXSEVEN` o `STOP99`. El orden de `players` es el orden de asiento; el primer jugador abre.

### Otros
| Endpoint | Descripción |
|---|---|
| `GET /health` | `{"status":"ok"}` |
| `GET /metrics` | Métricas Prometheus |

## WebSocket

```
ws://localhost:8000/ws/games/{gameId}?token=<token>
```

- El `playerId` sale del token (`sub` en JWT). Debe ser uno de los `playerId` con los que se creó la partida.
- **JWT de Identity** (`AUTH_MODE=jwt`): el mismo token que devuelve `POST /auth/login`. Se valida RS256 con la clave del JWKS (según `kid`), más `iss=mucard-identity`, `aud=mucard-api` y `exp`.
  - `ws://localhost:8000/ws/games/g1?token=<JWT>`
- **Token de desarrollo** (`AUTH_MODE=dev`): `dev:<playerId>[:<nickname>]`
  - `ws://localhost:8000/ws/games/g1?token=dev:p1:Ana`
  - `ws://localhost:8000/ws/games/g1?token=dev:p2:Diego`
- Al conectar, el servidor envía la `view` actual del jugador.
- Si el mismo jugador abre otra conexión, la anterior se cierra (4409). Al reconectar se avisa a los demás con `PLAYER_RECONNECTED`.
- Una desconexión **no** es abandono (se emite `PLAYER_DISCONNECTED`); abandonar es `LEAVE_GAME`.

### Cierres del WebSocket
| Código | Motivo |
|---|---|
| 4401 | Token ausente o inválido (`UNAUTHENTICATED`) |
| 4403 | El jugador no pertenece a la partida (`NOT_IN_GAME`) |
| 4404 | La partida no existe (`ROOM_NOT_FOUND`) |
| 4409 | Reemplazada por una nueva conexión del mismo jugador |
| 1000 | Cierre normal tras `LEAVE_GAME` |

### Probar con Postman
1. `POST http://localhost:8000/api/games` con el JSON de ejemplo.
2. New → WebSocket. Una pestaña por jugador, con su URL y token. **Connect**.
3. En cada pestaña: mensaje en formato JSON → **Send**.

### Mensajes del cliente al servidor

Comando:
```json
{"type": "command", "commandId": "c-0001", "action": "DRAW_CARD", "payload": {}}
```
`payload` es opcional si la acción no lleva campos. Campos de más o de tipo incorrecto dan `INVALID_PAYLOAD`.

Chat (máx. 500 caracteres):
```json
{"type": "chat", "commandId": "c-0090", "text": "¡Buena jugada!"}
```

Resincronizar (devuelve la `view` actual):
```json
{"type": "command", "commandId": "c-0071", "action": "RESYNC", "payload": {"lastSequence": 58}}
```

Reglas de `commandId`:
- Debe ser único por comando (se recomienda un UUID).
- Repetir el mismo `commandId` con el mismo contenido no se reejecuta (solo se reenvía la vista).
- Repetirlo con contenido distinto da `COMMAND_ID_REUSED`.
- Límite: 20 mensajes cada 5 s por conexión (`RATE_LIMITED`).

### Mensajes del servidor al cliente

**view** — estado público de la mesa + la mano privada del jugador que la recibe:
```json
{
  "type": "view",
  "sequence": 3,
  "ackCommandId": "c-0001",
  "payload": {
    "mode": "IN_TURN",
    "you": {
      "playerId": "p1",
      "status": "ACTIVE",
      "hand": [
        {"cardId": "r7-1", "color": "red", "type": "NUMBER", "value": 7},
        {"cardId": "wild-2", "color": null, "type": "WILD"}
      ]
    },
    "table": {
      "players": [
        {"playerId": "p1", "username": "Ana", "handCount": 7, "status": "ACTIVE"},
        {"playerId": "p2", "username": "Diego", "handCount": 7, "status": "ACTIVE"}
      ],
      "currentTurn": "p1",
      "direction": 1,
      "topCard": {"cardId": "b3-1", "color": "blue", "type": "NUMBER", "value": 3},
      "currentColor": "blue",
      "drawnThisTurn": false
    }
  }
}
```
(`hand` abreviada.) `ackCommandId` solo viene con valor para el jugador que envió el comando; para los demás es `null`.
`table` cambia según el juego:

- **Stop99:** `players`, `currentTurn`, `direction`, `total` (pila), `cardsToPlay` (cartas que el jugador actual aún debe jugar este turno).
- **SixSeven:** `players` (con `score`, `roundPoints`, `roundStatus` y `cards` visibles de cada jugador), `currentTurn`, `round`, `targetPoints`, `deckCount`.

`payload.mode` es el modo del jugador, que determina qué acciones puede hacer:

| Juego | Valores de `mode` |
|---|---|
| Solo | `IN_TURN`, `DRAWN` (ya robó), `SOLO_PENDING` (debe cantar ¡SOLO!), `WAITING`, `LEFT`, `FINISHED` |
| SixSeven | `IN_TURN`, `WAITING`, `FROZEN`, `STOOD`, `BUSTED`, `LEFT`, `FINISHED` |
| Stop99 | `IN_TURN`, `WAITING`, `ELIMINATED`, `LEFT`, `FINISHED` |

**event**:
```json
{"type": "event", "sequence": 4, "name": "TURN_CHANGED", "payload": {"playerId": "p2"}}
```

**error** (el estado no cambia):
```json
{"type": "error", "commandId": "c-0001", "code": "NOT_YOUR_TURN", "message": "NOT_YOUR_TURN"}
```

**chat**:
```json
{"type": "chat", "sequence": 60, "from": {"playerId": "p2", "username": "Diego"},
 "text": "¡Buena jugada!", "ts": "2026-11-29T22:10:00Z"}
```

## Acciones por juego

Todas se envían como `{"type":"command","commandId":"<único>","action":"<ACCIÓN>","payload":{...}}`.

### Comunes
| Acción | Payload | Descripción |
|---|---|---|
| `LEAVE_GAME` | — | Abandonar. El servidor cierra la conexión |
| `RESYNC` | `{"lastSequence": n}` | Devuelve la `view` actual |

### Solo
| Acción | Payload | Notas |
|---|---|---|
| `DRAW_CARD` | — | Roba una carta (una vez por turno). Si no es jugable, el turno pasa solo |
| `PLAY_CARD` | `{"cardId": "..."}` | Debe coincidir en color, número o símbolo con la carta superior |
| `PLAY_CARD` (comodín) | `{"cardId": "wild-1", "chosenColor": "blue"}` | `chosenColor` obligatorio en comodines y prohibido en el resto |
| `PASS_TURN` | — | Solo tras robar. Si quedó 1 carta y no cantó ¡SOLO!, roba 2 de penalización |
| `CALL_SOLO` | — | Cantar ¡SOLO! cuando queda 1 carta (cierra el turno) |

```json
{"type":"command","commandId":"c-0010","action":"DRAW_CARD"}
{"type":"command","commandId":"c-0011","action":"PLAY_CARD","payload":{"cardId":"r7-1"}}
{"type":"command","commandId":"c-0012","action":"PLAY_CARD","payload":{"cardId":"wild4-1","chosenColor":"red"}}
{"type":"command","commandId":"c-0013","action":"PASS_TURN"}
{"type":"command","commandId":"c-0014","action":"CALL_SOLO"}
```
Flujo: tras robar una carta jugable solo puede jugar esa o pasar. Al jugar y quedar con 1 carta, el turno espera a
que el jugador envíe `CALL_SOLO` (o `PASS_TURN`, con penalización). Quien juega su última carta gana de inmediato.

### SixSeven
| Acción | Payload | Notas |
|---|---|---|
| `DRAW_CARD` | — | Roba una carta; puede repetirse en el mismo turno |
| `STAND` | — | Plantarse: suma los puntos del turno y pasa el turno |
| `USE_FREEZE` | `{"targetPlayerId": "Diego"}` | Congela a un jugador que aún no ha jugado esta ronda (no a sí mismo). No termina el turno |
| `USE_MINUS` | `{"targetPlayerId": "Luis"}` | Termina el turno sin sumar puntos; resta el puntaje calculado al objetivo (puede ser él mismo) |

`targetPlayerId` acepta el **nickname** (o el `playerId`). Second Chance se usa automáticamente al sacar una repetida.
```json
{"type":"command","commandId":"c-0020","action":"DRAW_CARD"}
{"type":"command","commandId":"c-0021","action":"STAND"}
{"type":"command","commandId":"c-0022","action":"USE_FREEZE","payload":{"targetPlayerId":"Diego"}}
{"type":"command","commandId":"c-0023","action":"USE_MINUS","payload":{"targetPlayerId":"Luis"}}
```

### Stop99
| Acción | Payload | Notas |
|---|---|---|
| `PLAY_CARD` | `{"cardId": "..."}` | Única acción de juego. Los comodines (reversa, -n, Bota 2) también se juegan así |

```json
{"type":"command","commandId":"c-0030","action":"PLAY_CARD","payload":{"cardId":"n7-1"}}
{"type":"command","commandId":"c-0031","action":"PLAY_CARD","payload":{"cardId":"reverse-1"}}
{"type":"command","commandId":"c-0032","action":"PLAY_CARD","payload":{"cardId":"minus-5"}}
{"type":"command","commandId":"c-0033","action":"PLAY_CARD","payload":{"cardId":"bota2-1"}}
```
Las cartas `stop99-*` no se pueden jugar (`STOP99_CARD_NOT_PLAYABLE`); el descarte masivo es automático.
Si el jugador debe jugar dos cartas (`cardsToPlay: 2`), envía dos `PLAY_CARD` seguidos.

## Eventos principales

| Evento | Juego | Payload |
|---|---|---|
| `GAME_STARTED`, `TURN_CHANGED`, `PLAYER_LEFT`, `LEFT_GAME`*, `ELIMINATED`, `GAME_OVER` | Todos | ver protocolo |
| `PLAYER_DISCONNECTED`, `PLAYER_RECONNECTED` | Todos | `{"playerId"}` |
| `CARD_DRAWN` | Solo, SixSeven | `{"playerId"}` |
| `CARD_PLAYED` | Solo, Stop99 | `{"playerId", "card"}` |
| `TURN_SKIPPED`, `DIRECTION_CHANGED`, `COLOR_CHANGED`, `SOLO` | Solo | |
| `DIRECTION_CHANGED`, `STOP99_DISCARD`, `DOUBLE_PLAY_PENDING` | Stop99 | |
| `PLAYER_STOOD`, `FROZEN`, `MINUS_USED`, `SECOND_CHANCE_USED`, `PLAYER_BUSTED`, `SEVEN_UNIQUE`, `ROUND_STARTED`, `ROUND_ENDED` | SixSeven | |

\* `LEFT_GAME` solo se envía al jugador que abandona.

## Tabla de cardId

Cada `cardId` es único por carta física dentro de una partida. Los `type` aparecen en la `view`.

### Solo (108 cartas)
`c` = color: `r` red, `b` blue, `g` green, `y` yellow.

| Carta | Patrón de `cardId` | Ejemplos | Cant. | `type` |
|---|---|---|---|---|
| Número 0 | `{c}0-1` | `r0-1`, `b0-1` | 4 | `NUMBER` |
| Números 1-9 | `{c}{n}-{k}` (k = 1 o 2) | `r7-1`, `r7-2`, `g9-2` | 72 | `NUMBER` |
| Cambio de sentido | `{c}-rev-{k}` | `b-rev-1` | 8 | `REVERSE` |
| Salto de turno | `{c}-skip-{k}` | `y-skip-2` | 8 | `SKIP` |
| +2 | `{c}-draw2-{k}` | `g-draw2-1` | 8 | `DRAW_TWO` |
| Comodín cambio de color | `wild-{k}` (k = 1..4) | `wild-1` | 4 | `WILD` |
| +4 cambio de color | `wild4-{k}` (k = 1..4) | `wild4-3` | 4 | `WILD_DRAW_FOUR` |

### SixSeven (127 cartas)
Estas cartas no se juegan por `cardId` (no hay `PLAY_CARD`); los ids aparecen en la `view`.

| Carta | Patrón de `cardId` | Ejemplos | Cant. | `type` |
|---|---|---|---|---|
| Número n (0-12) | `n{n}-{k}` (k = 1..máx(1, n)) | `n0-1`, `n2-2`, `n12-12` | 79 | `NUMBER` (`value` = n) |
| Second Chance | `sc-{g}` (g = 1..4) | `sc-1` | 4 | `SECOND_CHANCE` |
| Freeze | `freeze-{g}` | `freeze-2` | 4 | `FREEZE` |
| Resta (-) | `minus-{g}` | `minus-1` | 4 | `MINUS` |
| +n (n = 1..5) | `plus{n}-{g}` | `plus3-2` | 20 | `PLUS_N` (`value` = n) |
| ×n (n = 2..5) | `x{n}-{g}` | `x2-1` | 16 | `TIMES_N` (`value` = n) |

El número n aparece n veces (el 0 y el 1, una vez).

### Stop99 (63 cartas)

| Carta | Patrón de `cardId` | Ejemplos | Cant. | `type` |
|---|---|---|---|---|
| Número 0-10 | `n{n}-{k}` (k = 1..4) | `n7-1`, `n10-4` | 44 | `NUMBER` (`value` = n) |
| Reversa | `reverse-{k}` (k = 1..2) | `reverse-1` | 2 | `REVERSE` |
| Bota 2 | `bota2-{k}` (k = 1..2) | `bota2-2` | 2 | `DOUBLE_PLAY` |
| -n (n = 1..9) | `minus-{n}` | `minus-5` | 9 | `SUBTRACT` (`value` = n) |
| Stop99 (relleno) | `stop99-{k}` (k = 1..6) | `stop99-1` | 6 | `STOP99` |

## Códigos de error principales

Respuesta `error` con `code`. Catálogo completo en el documento del protocolo.

| Grupo | Códigos |
|---|---|
| Generales | `MALFORMED_MESSAGE`, `UNKNOWN_ACTION`, `INVALID_PAYLOAD`, `UNAUTHENTICATED`, `ROOM_NOT_FOUND`, `NOT_IN_GAME`, `GAME_FINISHED`, `PLAYER_ELIMINATED`, `NOT_YOUR_TURN`, `ACTION_NOT_ALLOWED_IN_MODE`, `CARD_NOT_IN_HAND`, `INVALID_TARGET`, `COMMAND_ID_REUSED`, `INVALID_SEQUENCE`, `RATE_LIMITED`, `INTERNAL_ERROR` |
| Solo | `CARD_NOT_PLAYABLE`, `COLOR_REQUIRED`, `COLOR_NOT_ALLOWED`, `INVALID_COLOR`, `ALREADY_DRAWN`, `MUST_DRAW_BEFORE_PASS`, `ONLY_DRAWN_CARD_PLAYABLE`, `SOLO_NOT_APPLICABLE` |
| SixSeven | `PLAYER_ALREADY_STOOD`, `PLAYER_FROZEN`, `NO_FREEZE_AVAILABLE`, `NO_MINUS_AVAILABLE`, `TARGET_NOT_ELIGIBLE` |
| Stop99 | `STOP99_CARD_NOT_PLAYABLE` |

## Kafka (eventos de integración)

El Game Engine publica en Kafka **hechos importantes ya ocurridos** en las partidas, para que otros servicios
(Lobby, estadísticas, auditoría) reaccionen sin hablar directamente con el motor. Es comunicación **de salida**:
el Engine no consume nada de Kafka (las partidas se crean por `POST /api/games`).

Los eventos de Kafka son un resumen **público**: nunca incluyen manos, vistas, chat ni conexiones.
Lo que ven los jugadores en tiempo real viaja por WebSocket, no por Kafka.

### Topics

| Topic | Eventos | Uso |
|---|---|---|
| `mucard.game.lifecycle` | `GameStarted`, `PlayerAbandoned`, `PlayerEliminated`, `GameFinished` | Lobby / estadísticas (pocos mensajes por partida) |
| `mucard.game.activity` | `CardPlayed`, `TurnAdvanced` | Auditoría y analítica (alto volumen: uno por carta y por turno) |

- **Clave del mensaje:** `gameId`. Todos los eventos de una partida van a la misma partición y llegan **en orden** a quien los consuma.
- **Valor:** JSON UTF-8 (envelope descrito abajo).
- **Header:** `eventType` (ej. `GameFinished`), para filtrar sin deserializar el valor.
- **Particiones:** 3 por topic, replicación 1 (un solo broker en desarrollo).
- No hay orden garantizado **entre** los dos topics, solo dentro de cada uno.

### Envelope

Todos los eventos comparten esta estructura:

```json
{
  "eventId": "g1:12",
  "type": "GameFinished",
  "version": 1,
  "gameId": "g1",
  "mode": "SOLO",
  "sequence": 12,
  "occurredAt": "2026-11-29T22:10:00.123Z",
  "payload": { }
}
```

| Campo | Tipo | Descripción |
|---|---|---|
| `eventId` | string | `{gameId}:{sequence}`. Único y determinista: **úselo para deduplicar** |
| `type` | string | Nombre del evento (tabla de abajo) |
| `version` | int | Versión del esquema del evento (hoy `1`) |
| `gameId` | string | Id de la partida (el mismo que envía el Lobby en `POST /api/games`) |
| `mode` | string | `SOLO`, `SIXSEVEN` o `STOP99` |
| `sequence` | int | Contador de la partida (el mismo que ven los clientes por WebSocket). Crece, pero puede tener saltos |
| `occurredAt` | string | ISO-8601 en UTC. Todos los eventos generados por un mismo comando comparten el valor |
| `payload` | object | Contenido específico del evento |

### Catálogo de eventos

| Evento | Topic | Cuándo se emite | Juegos |
|---|---|---|---|
| `GameStarted` | lifecycle | Al crear la partida (`POST /api/games`), **no** cuando se conectan los jugadores | Todos |
| `PlayerAbandoned` | lifecycle | Un jugador **activo** manda `LEAVE_GAME` (los eliminados que se van no lo generan) | Todos |
| `PlayerEliminated` | lifecycle | Un jugador queda eliminado | Stop99 |
| `GameFinished` | lifecycle | Termina la partida | Todos |
| `CardPlayed` | activity | Se juega una carta | Solo, Stop99 |
| `TurnAdvanced` | activity | Empieza el turno de un jugador | Todos |

#### `GameStarted`
`players` va en orden de asiento.
```json
{"players": [{"playerId": "uuid-1", "username": "Ana"}, {"playerId": "uuid-2", "username": "Diego"}]}
```

#### `PlayerAbandoned`
```json
{"playerId": "uuid-2"}
```

#### `PlayerEliminated`
`reason`: `OVER_99` (se pasó de 99) o `CANNOT_PLAY_TWO` (debía jugar dos cartas y no pudo).
```json
{"playerId": "uuid-3", "reason": "OVER_99"}
```

#### `GameFinished`
- `winnerId`: ganador (posición 1).
- `endReason`: `NORMAL` (terminó por las reglas del juego) o `ABANDONMENT` (terminó porque los demás abandonaron).
- `results`: todos los jugadores ordenados por `position` (1 = primero). Incluye a quienes abandonaron o fueron eliminados, al final.
- `score`: puntaje final, **solo en SixSeven**; en Solo y Stop99 es `null`.

```json
{
  "winnerId": "uuid-1",
  "endReason": "NORMAL",
  "results": [
    {"playerId": "uuid-1", "position": 1, "score": 214},
    {"playerId": "uuid-2", "position": 2, "score": 187}
  ]
}
```

#### `CardPlayed`
`color` puede ser `null` (comodines y cartas de Stop99); `value` solo aparece en cartas con valor numérico.
```json
{"playerId": "uuid-1", "card": {"cardId": "r7-1", "color": "red", "type": "NUMBER", "value": 7}}
```

#### `TurnAdvanced`
`playerId` es el jugador al que le toca ahora.
```json
{"playerId": "uuid-2"}
```

Ejemplo de mensaje completo (`mucard.game.lifecycle`, clave `g1`):
```json
{
  "eventId": "g1:57", "type": "GameFinished", "version": 1, "gameId": "g1", "mode": "SIXSEVEN",
  "sequence": 57, "occurredAt": "2026-11-29T22:10:00.123Z",
  "payload": {
    "winnerId": "uuid-1", "endReason": "NORMAL",
    "results": [
      {"playerId": "uuid-1", "position": 1, "score": 214},
      {"playerId": "uuid-2", "position": 2, "score": 187}
    ]
  }
}
```

### Garantías y cómo consumir

- **At-least-once:** un evento puede llegar más de una vez. **Deduplique por `eventId`.**
- **Orden:** garantizado por partida dentro de cada topic (por la clave `gameId`).
- **Best-effort:** si Kafka no responde, la partida sigue y esos eventos se pierden (queda un error en el log del Engine). No hay outbox todavía.
- **Compatibilidad:** se pueden agregar campos nuevos sin cambiar `version`, así que **ignore los campos y los `type` que no conozca**. Un cambio incompatible subirá `version`.
- **Consumer group:** use uno propio por servicio (ej. `lobby-stats`) y confirme el offset **después** de procesar el evento. Con `auto.offset.reset=earliest` leerá el historial al empezar.
- **Dirección del broker:** desde su máquina `localhost:29092`; desde otro contenedor o desde Kind `kafka:9092`.

Ejemplo de consumidor (Python, `pip install aiokafka`):
```python
import asyncio, json
from aiokafka import AIOKafkaConsumer

async def main():
    consumer = AIOKafkaConsumer(
        "mucard.game.lifecycle", bootstrap_servers="localhost:29092",
        group_id="lobby-stats", enable_auto_commit=False, auto_offset_reset="earliest")
    await consumer.start()
    try:
        async for msg in consumer:
            event = json.loads(msg.value)
            print(event["type"], event["gameId"], event["payload"])   # aquí: deduplicar por eventId y procesar
            await consumer.commit()
    finally:
        await consumer.stop()

asyncio.run(main())
```

Para ver los mensajes sin escribir código: Kafka UI en http://localhost:8085 → Topics, o
```
docker exec mucard-kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 --topic mucard.game.lifecycle --from-beginning
```

### Configuración y arranque

Variables del Game Engine:

| Variable | Valores | Por defecto | Descripción |
|---|---|---|---|
| `MESSAGING` | `null` \| `kafka` | `null` | `kafka` publica los eventos; `null` los descarta |
| `KAFKA_BOOTSTRAP_SERVERS` | `host:puerto` | `localhost:29092` | Con `MESSAGING=kafka`, el Engine falla al arrancar si no hay conexión |

Levantar Kafka y crear los topics (los topics se crean **una vez por cada Kafka**; no viajan con el repositorio):
```
docker compose up -d kafka kafka-ui

docker exec mucard-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic mucard.game.lifecycle --partitions 3 --replication-factor 1
docker exec mucard-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server