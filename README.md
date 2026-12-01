# muCARD — Game Engine

Servicio que mantiene el estado autoritativo de cada partida de cartas de muCARD y lo comunica a los
jugadores por WebSocket. Juegos soportados: **Solo**, **SixSeven** y **Stop99**.

- Python 3.10+ (la imagen Docker usa 3.12), FastAPI + uvicorn
- Persistencia en MongoDB (o en memoria, para pruebas)
- Eventos de integración hacia Kafka (solo salida)
- Arquitectura hexagonal (dominio, aplicación, adaptadores)
- El servidor es la única fuente de verdad: los comandos se validan en el dominio antes de cambiar el estado

## Índice

1. [Arquitectura](#arquitectura)
2. [Levantar con Docker](#levantar-con-docker)
3. [Desarrollo local](#desarrollo-local)
4. [Variables de entorno](#variables-de-entorno)
5. [API HTTP](#api-http)
6. [WebSocket](#websocket)
7. [Acciones por juego](#acciones-por-juego)
8. [Eventos WebSocket](#eventos-websocket)
9. [Eventos Kafka](#eventos-kafka)
10. [Documentación Swagger, métricas y monitoreo](#documentación-swagger-métricas-y-monitoreo)
11. [Pruebas manuales](#pruebas-manuales)
12. [Limitaciones conocidas](#limitaciones-conocidas)

## Arquitectura

El código sigue una arquitectura hexagonal. Las dependencias apuntan hacia el dominio: el dominio no importa
nada de la aplicación ni de la infraestructura.

```
src/
├── main.py                       # composición: app FastAPI, lifespan, /health y /metrics
├── domain/                       # reglas puras de juego, sin dependencias externas
│   ├── shared/                   # GameSession, GameRules (Strategy), Card, Deck, Player, TurnOrder,
│   │                             # DomainError/ErrorCode, DomainEvent/EventName, validación de payload, Action
│   ├── solo/  sixseven/  stop99/ # reglas (rules.py), estado (state.py) y baraja (deck.py) de cada juego
│   └── registry.py               # GameMode -> GameRules
├── application/                  # casos de uso y puertos
│   ├── commands/                 # CreateGame, ExecuteGameCommand, SendChat, NotifyConnection
│   ├── queries/                  # GetPlayerView
│   ├── ports/                    # GameRepository, Broadcaster, EventPublisher, TokenVerifier
│   ├── envelopes.py              # mensajes de salida: event, view, error
│   ├── integration_events.py     # eventos de dominio -> eventos de integración (Kafka)
│   └── game_locks.py             # un lock asyncio por partida
└── infrastructure/
    ├── config/                   # settings.py (variables de entorno) y container.py (inyección de dependencias)
    └── adapters/
        ├── http/                 # games_router.py: POST /api/games
        ├── websocket/            # game_socket.py (endpoint), connection_manager.py, rate_limiter.py
        ├── persistence/          # in_memory_game_repository.py, mongo_game_repository.py, game_record_serializer.py
        ├── security/             # dev_token_verifier.py (desarrollo), jwt_token_verifier.py (RS256 con JWKS)
        └── messaging/            # kafka_event_publisher.py, null_event_publisher.py
```

**Puertos y adaptadores**

| Puerto (`application/ports`) | Adaptadores | Elegido por |
|---|---|---|
| `GameRepository` | `InMemoryGameRepository`, `MongoGameRepository` | `PERSISTENCE` |
| `Broadcaster` | `ConnectionManager` (conexiones WebSocket del proceso) | fijo |
| `EventPublisher` | `KafkaEventPublisher`, `NullEventPublisher` | `MESSAGING` |
| `TokenVerifier` | `DevTokenVerifier`, `JwtTokenVerifier` | `AUTH_MODE` |

**Flujo de un comando**: el adaptador WebSocket parsea el mensaje y llama a `ExecuteGameCommand`. Ese caso de uso
toma el lock de la partida, busca el registro, consulta el `GameRules` del modo y ejecuta el comando. Si las reglas
lanzan `DomainError`, el estado no cambia y el cliente recibe un `error`. Si pasan, se guarda un snapshot, se envían
los `event` y una `view` a cada jugador, y se publican los eventos de integración en Kafka (best-effort).

La composición de dependencias está en `infrastructure/config/container.py`. `start()` falla al arrancar si
MongoDB o Kafka no responden (solo cuando están configurados).

## Levantar con Docker

Requiere Docker con Compose y la red compartida `mucard-net`. El compose del servicio define su propia
infraestructura (Kafka, Kafka UI, MongoDB, Mongo Express) y usa `mucard-net` como red externa.

```bash
# 1. Una sola vez por máquina
docker network create mucard-net

# 2. Configuración: copiar la plantilla y completar los valores
cp .env.example .env

# 3. Levantar todo
docker compose up -d --build
```

Puertos publicados solo en `127.0.0.1`:

| Servicio | Dirección |
|---|---|
| Game Engine | `http://127.0.0.1:8000` (Swagger en `/docs`) |
| Kafka (desde el host) | `127.0.0.1:29092` |
| Kafka UI | `http://127.0.0.1:8085` |
| MongoDB | `127.0.0.1:27017` |
| Mongo Express | `http://127.0.0.1:8081` |

Notas sobre el compose:

- `.env` solo sirve para sustituir variables dentro de `docker-compose.yml`. No se inyecta como entorno del
  contenedor (no hay `env_file`); las variables del contenedor están en el bloque `environment` del servicio
  `game-engine`.
- En el contenedor `PERSISTENCE=mongo`, `MESSAGING=kafka` y `JWKS_URL=http://identity:3001/.well-known/jwks.json`
  están fijados en el compose. Para `JWKS_URL` hace falta que el servicio Identity esté en `mucard-net` con el
  nombre `identity`.
- `AUTH_MODE` vale `jwt` si no se define en `.env` (`${AUTH_MODE:-jwt}`). Para pruebas sin Identity hay que
  poner `AUTH_MODE=dev` en `.env`.
- `INTERNAL_API_KEY` no tiene valor por defecto en el compose. Si queda vacía, `POST /api/games` no exige clave.
- El `game-engine` arranca solo cuando Mongo y Kafka están sanos, y tiene un healthcheck contra `/health`.
- La imagen corre como usuario no root (`app`, uid 10001) y ejecuta `uvicorn src.main:app` en el puerto 8000.

## Desarrollo local

Desde la raíz del repositorio (los imports son relativos al paquete `src`):

```bash
python -m venv .venv
source .venv/bin/activate        # en Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Infraestructura opcional (Mongo y Mongo Express)
docker compose up -d mongo mongo-express

# Servicio
uvicorn src.main:app --reload --port 8000 --env-file .env
```

Para probar sin Mongo ni Kafka ni Identity, basta con:

```bash
PERSISTENCE=memory MESSAGING=null AUTH_MODE=dev uvicorn src.main:app --reload --port 8000
```

Con `PERSISTENCE=memory` las partidas se pierden al reiniciar el proceso.

Dependencias (`requirements.txt`): `fastapi`, `uvicorn[standard]`, `PyJWT[crypto]>=2.10`, `prometheus-client`,
`pymongo>=4.13`, `aiokafka`.

## Variables de entorno

Valores por defecto de `src/infrastructure/config/settings.py`. No se documentan valores secretos: los ejemplos
usan marcadores.

| Variable | Valores | Por defecto | Descripción |
|---|---|---|---|
| `PERSISTENCE` | `memory` \| `mongo` | `memory` | Cualquier valor distinto de `mongo` usa memoria, sin error |
| `MONGO_URI` | URI de MongoDB | `mongodb://localhost:27017` | Ej.: `mongodb://<usuario>:<clave>@localhost:27017/?authSource=admin` |
| `MONGO_DB` | texto | `mucard_game` | Base de datos. Las partidas van en la colección `games` |
| `MESSAGING` | `null` \| `kafka` | `null` | Cualquier valor distinto de `kafka` descarta los eventos, sin error |
| `KAFKA_BOOTSTRAP_SERVERS` | `host:puerto` | `localhost:29092` | Con `MESSAGING=kafka`, el servicio falla al arrancar si Kafka no responde |
| `AUTH_MODE` | `dev` \| `jwt` | `dev` | Cualquier otro valor impide arrancar. Debe coincidir con el modo del frontend |
| `JWKS_URL` | URL | vacío | JWKS de Identity. Obligatoria con `AUTH_MODE=jwt` |
| `JWT_ISSUER` | texto | `mucard-identity` | Valor esperado del claim `iss` |
| `JWT_AUDIENCE` | texto | `mucard-api` | Valor esperado del claim `aud`. Vacío = no se valida `aud` |
| `INTERNAL_API_KEY` | texto | vacío | Si tiene valor, `POST /api/games` exige el header `X-Internal-Key` con ese mismo valor |

Variables que usa solo `docker-compose.yml` (sustitución desde `.env`):

| Variable | Uso |
|---|---|
| `MONGO_USER`, `MONGO_PASSWORD` | Usuario y clave del Mongo del compose (y de Mongo Express) |
| `MONGO_DB` | Base de datos (por defecto `mucard_game`) |
| `AUTH_MODE` | Modo de autenticación del contenedor (por defecto `jwt`) |
| `INTERNAL_API_KEY` | Clave compartida con el Lobby |

`.env` está en `.gitignore` y no se versiona. Solo se versiona `.env.example`, que debe mantenerse sin secretos.

## API HTTP

Todos los endpoints HTTP están documentados en Swagger (`/docs`) y en el esquema OpenAPI (`/openapi.json`).

| Método | Ruta | Tag | Descripción |
|---|---|---|---|
| `POST` | `/api/games` | Partidas | Crea e inicia una partida. Lo invoca el Lobby |
| `GET` | `/health` | Sistema | `{"status":"ok"}` |
| `GET` | `/metrics` | Sistema | Métricas en formato Prometheus |

### `POST /api/games`

Crea la partida, reparte las cartas y la deja en curso. Es **idempotente**: si el `gameId` ya existe, responde
`201` y no modifica la partida (tampoco compara modo ni jugadores).

Header opcional o obligatorio según configuración: `X-Internal-Key: <INTERNAL_API_KEY>`.

Cuerpo:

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

- `gameId`: texto, lo asigna el Lobby.
- `mode`: `SOLO`, `SIXSEVEN` o `STOP99`.
- `players`: en orden de asiento; el primero abre la partida. Cada juego admite de **2 a 4** jugadores.
- `playerId`: el `sub` del JWT del jugador (en desarrollo, el id de `dev:<playerId>`). No puede repetirse.
- `username`: nombre visible en la mesa.

Respuesta `201`:

```json
{"gameId": "g1", "mode": "SOLO", "players": ["p1", "p2", "p3"]}
```

| Código | Cuándo |
|---|---|
| `201` | Partida creada, o ya existía (idempotencia) |
| `401` | Falta `X-Internal-Key` o no coincide con `INTERNAL_API_KEY` (solo si la clave está definida). Cuerpo: `{"detail": "Solo el Lobby puede crear partidas"}` |
| `422` | `playerId` repetidos (`{"detail": "playerId repetidos"}`), cantidad de jugadores fuera de 2–4, o cuerpo mal formado / `mode` desconocido (formato de validación de FastAPI) |

## WebSocket

```
ws://<host>:8000/ws/games/{gameId}?token=<token>
```

Con el compose, el servicio solo escucha en `127.0.0.1:8000`. El acceso remoto entra por el frontend.

**Autenticación** (`AUTH_MODE`):

- `jwt`: el token es el JWT de Identity (`POST /auth/login`). Se valida RS256 con la clave del JWKS según el
  `kid` del header. Requiere `exp`, `sub` e `iss`; `iss` debe ser `JWT_ISSUER` y `aud` debe ser `JWT_AUDIENCE`
  (si está definida). El `playerId` es el claim `sub`. El claim `nickname` no se usa dentro de la partida:
  el nombre lo fija el Lobby en `POST /api/games`.
- `dev`: el token es `dev:<playerId>` o `dev:<playerId>:<nickname>`. **Sin seguridad: cualquiera puede
  suplantar a cualquier jugador. No usar en producción.** Si se envía un token `dev:` con `AUTH_MODE=jwt`,
  se rechaza.

Ejemplos (modo `dev`):

```
ws://localhost:8000/ws/games/g1?token=dev:p1:Ana
ws://localhost:8000/ws/games/g1?token=dev:p2:Diego
```

**Flujo de conexión**

1. El servidor acepta el WebSocket y valida el token y la pertenencia a la partida.
2. Si falla, envía un `error` con `commandId: null` y cierra con el código de la tabla de cierres.
3. Si todo está bien, envía la `view` actual del jugador.
4. Si el jugador ya tenía otra conexión abierta, la anterior se cierra con `4409`.
5. Si es una reconexión, se emite `PLAYER_RECONNECTED` a la partida. Una desconexión **no** es
   abandono: se emite `PLAYER_DISCONNECTED` y la partida sigue. Para abandonar se envía `LEAVE_GAME`.

**Cierres del WebSocket**

| Código | Motivo |
|---|---|
| `1000` | Cierre normal tras un `LEAVE_GAME` aceptado |
| `4400` | Otro error al conectar |
| `4401` | Token ausente o inválido (`UNAUTHENTICATED`) |
| `4403` | El jugador no pertenece a la partida (`NOT_IN_GAME`) |
| `4404` | La partida no existe (`ROOM_NOT_FOUND`) |
| `4409` | Reemplazada por una nueva conexión del mismo jugador |

### Mensajes del cliente al servidor

Todo mensaje es JSON de texto con `type` y `commandId`. `commandId` debe ser un string único por comando
(se recomienda un UUID). Sin `type` válido, sin `commandId` o sin `action` en un comando, el servidor responde
`MALFORMED_MESSAGE`.

**Comando** (`type: "command"`):

```json
{"type": "command", "commandId": "c-0001", "action": "DRAW_CARD", "payload": {}}
```

`payload` es opcional. Campos de más, faltantes o de tipo incorrecto dan `INVALID_PAYLOAD`.

**Chat** (`type: "chat"`). El texto no puede estar vacío ni tener más de 500 caracteres (se mide antes de quitar los
espacios de los extremos). Si no cumple, responde `INVALID_PAYLOAD`:

```json
{"type": "chat", "commandId": "c-0090", "text": "¡Buena jugada!"}
```

**Resincronizar** (`action: "RESYNC"`): devuelve una `view` sin ejecutar nada. `lastSequence` es obligatorio y debe ser
un entero (si no, `INVALID_PAYLOAD`). Si es mayor que la `sequence` actual de la partida, responde `INVALID_SEQUENCE`.

```json
{"type": "command", "commandId": "c-0071", "action": "RESYNC", "payload": {"lastSequence": 58}}
```

**Abandonar** (`action: "LEAVE_GAME"`): permitido siempre, incluso para jugadores eliminados. Tras aceptarlo,
el servidor cierra la conexión con `1000`.

**Reglas de `commandId`**

- Repetir el mismo `commandId` con el mismo contenido **no** vuelve a ejecutar el comando: solo se reenvía la `view`
  (o no se reenvía nada, en el caso de chat).
- Repetirlo con contenido distinto da `COMMAND_ID_REUSED`.
- Cada partida recuerda los últimos 200 `commandId` aproximadamente.
- Límite: 20 mensajes cada 5 segundos por conexión. Si se supera, responde `RATE_LIMITED` y el mensaje no se
  procesa.

### Mensajes del servidor al cliente

Hay tres envelopes: `view`, `event` y `error`, más `chat`.

**`view`**: estado público de la mesa y la mano privada del jugador que la recibe. Cada comando aceptado genera una
`view` para cada jugador que no haya abandonado. `ackCommandId` solo tiene valor en la `view` del jugador que envió
el comando; para los demás es `null`.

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
      "drawnThisTurn": false,
      "soloExposed": null,
      "soloPrecalled": false
    }
  }
}
```

(El ejemplo es de Solo y omite algunas cartas de la mano.) `table` depende del juego:

- **Solo:** `players` (`playerId`, `username`, `handCount`, `status`), `currentTurn`, `direction`, `topCard`,
  `currentColor`, `drawnThisTurn`, `soloExposed` (jugador con una carta sin haber cantado ¡SOLO!, o `null`) y
  `soloPrecalled`.
- **Stop99:** `players`, `currentTurn`, `direction`, `total` (la pila), `cardsToPlay` (cartas que el jugador
  actual aún debe jugar en este turno: 1 o 2).
- **SixSeven:** `players` (con `score`, `roundPoints`, `roundStatus` y `cards`, que son públicas), `currentTurn`,
  `round`, `targetPoints`, `deckCount`.

`payload.mode` es el modo del jugador que recibe la `view`:

| Juego | Valores de `mode` |
|---|---|
| Solo | `IN_TURN`, `DRAWN` (ya robó este turno), `WAITING`, `LEFT`, `FINISHED` |
| SixSeven | `IN_TURN`, `WAITING`, `FROZEN`, `STOOD`, `BUSTED`, `LEFT`, `FINISHED` |
| Stop99 | `IN_TURN`, `WAITING`, `ELIMINATED`, `LEFT`, `FINISHED` |

`you.status` es `ACTIVE`, `ELIMINATED` o `LEFT`.

**`event`**: hecho ocurrido en la partida. `sequence` crece con cada evento, con cada chat y con cada
reconexión o desconexión, así que puede haber saltos en la numeración que ve un cliente.

```json
{"type": "event", "sequence": 4, "name": "TURN_CHANGED", "payload": {"playerId": "p2"}}
```

**`error`**: el comando fue rechazado y el estado no cambió. Solo lo recibe quien envió el comando.

```json
{"type": "error", "commandId": "c-0001", "code": "NOT_YOUR_TURN", "message": "NOT_YOUR_TURN"}
```

**`chat`**: mensaje de chat de un jugador. Se envía a todas las conexiones de la partida, incluida la del remitente.
No tiene `ackCommandId` ni `view`. Un jugador que abandonó no puede escribir (`NOT_IN_GAME`).

```json
{"type": "chat", "sequence": 60, "from": {"playerId": "p2", "username": "Diego"},
 "text": "¡Buena jugada!", "ts": "2026-11-29T22:10:00Z"}
```

## Acciones por juego

Todas se envían como `{"type":"command","commandId":"<único>","action":"<ACCIÓN>","payload":{...}}`.

Comunes a los tres juegos:

| Acción | Payload | Descripción |
|---|---|---|
| `LEAVE_GAME` | — | Abandona la partida. Si era un jugador activo, se emite `PLAYER_LEFT` |
| `RESYNC` | `{"lastSequence": n}` | Devuelve la `view` actual |

Si la acción no existe en el protocolo responde `UNKNOWN_ACTION`. Si existe pero no aplica al juego de la
partida, responde `ACTION_NOT_ALLOWED_IN_MODE`.

### Solo

Mazo de 108 cartas. Cada jugador recibe 7. Gana quien se queda sin cartas primero. Modo de 2 a 4 jugadores.

| Acción | Payload | Notas |
|---|---|---|
| `DRAW_CARD` | — | Roba una carta (una vez por turno). Si la carta robada no es jugable, el turno pasa solo |
| `PLAY_CARD` | `{"cardId": "..."}` | La carta debe coincidir en color, número o símbolo con la carta superior |
| `PLAY_CARD` (comodín) | `{"cardId": "wild-1", "chosenColor": "blue"}` | `chosenColor` es obligatorio en comodines y no se admite en el resto. Valores: `red`, `blue`, `green`, `yellow` |
| `PASS_TURN` | — | Pasa el turno. Solo se puede después de robar |
| `CALL_SOLO` | — | Canta ¡SOLO! (ver flujo abajo) |

```json
{"type":"command","commandId":"c-0010","action":"DRAW_CARD"}
{"type":"command","commandId":"c-0011","action":"PLAY_CARD","payload":{"cardId":"r7-1"}}
{"type":"command","commandId":"c-0012","action":"PLAY_CARD","payload":{"cardId":"wild4-1","chosenColor":"red"}}
{"type":"command","commandId":"c-0013","action":"PASS_TURN"}
{"type":"command","commandId":"c-0014","action":"CALL_SOLO"}
```

Reglas:

- Tras robar una carta jugable, solo se puede jugar esa carta o pasar.
- Las cartas `SKIP` y `DRAW_TWO` / `WILD_DRAW_FOUR` hacen que el siguiente jugador pierda el turno (y, en +2 y +4,
  robe 2 o 4 cartas). `REVERSE` cambia el sentido.
- **¡SOLO!:**
  - *Cantar a tiempo*: en tu turno, con 2 cartas en mano, `CALL_SOLO` marca el canto anticipado. Se emite `SOLO`
    con `"early": true`. Con el canto anticipado no hay penalización posterior.
  - *Quedarse con 1 carta sin cantar*: al jugar la penúltima carta, el turno pasa normalmente y el jugador queda
    expuesto (`soloExposed`) hasta la siguiente acción de juego de cualquiera (robar, jugar o pasar).
    Durante ese lapso:
    - El propio jugador puede enviar `CALL_SOLO` para salvarse (evento `SOLO`, sin `early`).
    - Cualquier otro jugador puede enviar `CALL_SOLO` para pillarlo: el atrapado roba 2 cartas y se emite
      `SOLO_CAUGHT`.
  - Si no aplica ninguno de los casos, responde `SOLO_NOT_APPLICABLE`.
- `PASS_TURN` no tiene penalización. La penalización solo ocurre cuando otro jugador pilla el ¡SOLO!.
- Quien juega su última carta gana de inmediato.

### SixSeven

Cada jugador tiene un turno por ronda: roba cartas una a una y decide cuándo plantarse. Modo de 2 a 4 jugadores.
Gana quien llega a **2000 puntos** al cerrar una ronda, si no hay empate en la cima; si hay empate, se juega otra ronda.

| Acción | Payload | Notas |
|---|---|---|
| `DRAW_CARD` | — | Roba una carta. Puede repetirse en el turno |
| `STAND` | — | Se planta: suma los puntos del turno y pasa el turno |
| `USE_FREEZE` | `{"targetPlayerId": "Diego"}` | Congela a un jugador que aún no ha jugado esta ronda (no a sí mismo). No termina el turno |
| `USE_MINUS` | `{"targetPlayerId": "Luis"}` | Termina el turno sin sumar puntos y resta el puntaje de la mano al objetivo, que puede ser uno mismo. El puntaje no baja de 0 |

`targetPlayerId` acepta el `playerId` o el **nickname** (`username`). Si no coincide con ningún jugador activo,
responde `INVALID_TARGET`.

```json
{"type":"command","commandId":"c-0020","action":"DRAW_CARD"}
{"type":"command","commandId":"c-0021","action":"STAND"}
{"type":"command","commandId":"c-0022","action":"USE_FREEZE","payload":{"targetPlayerId":"Diego"}}
{"type":"command","commandId":"c-0023","action":"USE_MINUS","payload":{"targetPlayerId":"Luis"}}
```

Reglas:

- Sacar un número que ya está en la mano es **repetida**: el jugador queda con 0 puntos en la ronda y sale de
  ella. Si tiene una carta `SECOND_CHANCE` que no se haya usado en el turno, se usa automáticamente y la repetida
  se descarta.
- Puntaje del turno: suma de números y de `+n`, multiplicado por cada `×n` de la mano.
- Al cerrar la ronda, quien más puntos sumó en ella recibe 20 puntos de bono (si nadie sumó puntos, no hay bono).
- Con 7 números distintos en la mano, el jugador suma 15 puntos de bono y la ronda termina de inmediato
  (sin el bono de 20 de cierre de ronda).
- Si el mazo se agota, el jugador se planta a la fuerza.

### Stop99

Pila total: quien la lleva por encima de 99 queda eliminado. Cada jugador tiene 4 cartas y las repone al terminar su
turno. Modo de 2 a 4 jugadores.

| Acción | Payload | Notas |
|---|---|---|
| `PLAY_CARD` | `{"cardId": "..."}` | Es la única acción de juego. Todas las cartas (números, `-n`, reversa, Bota 2) se juegan así |

```json
{"type":"command","commandId":"c-0030","action":"PLAY_CARD","payload":{"cardId":"n7-1"}}
{"type":"command","commandId":"c-0031","action":"PLAY_CARD","payload":{"cardId":"reverse-1"}}
{"type":"command","commandId":"c-0032","action":"PLAY_CARD","payload":{"cardId":"minus-5"}}
{"type":"command","commandId":"c-0033","action":"PLAY_CARD","payload":{"cardId":"bota2-1"}}
```

Reglas:

- Los números suman a la pila; `-n` la resta (sin bajar de 0); la reversa cambia el sentido.
- Si la pila supera 99, quien jugó queda **eliminado** (`OVER_99`) y la carta no suma.
- La Bota 2 obliga al siguiente jugador a jugar **dos** cartas (`DOUBLE_PLAY_PENDING`, `cardsToPlay: 2`). Envía dos
  `PLAY_CARD` seguidos. Si no tiene dos cartas jugables, queda eliminado (`CANNOT_PLAY_TWO`).
- Las cartas `stop99-*` no se pueden jugar (`STOP99_CARD_NOT_PLAYABLE`). Si un jugador tiene solo esas cartas,
  se descartan y roba 4 nuevas automáticamente (`STOP99_DISCARD`).
- Gana el último jugador que queda en la partida.

## Eventos WebSocket

Los eventos viajan como `{"type":"event","sequence":n,"name":"<NOMBRE>","payload":{...}}`. Salvo que se indique,
se envían a todos los jugadores de la partida.

| Evento | Payload | Juegos | Cuándo |
|---|---|---|---|
| `TURN_CHANGED` | `{"playerId"}` | Todos | Empieza el turno del jugador |
| `PLAYER_LEFT` | `{"playerId"}` | Todos | Un jugador **activo** abandonó |
| `LEFT_GAME` | `{}` | Todos | Solo al jugador que abandona |
| `PLAYER_DISCONNECTED` / `PLAYER_RECONNECTED` | `{"playerId"}` | Todos | Desconexión o reconexión de un jugador |
| `GAME_OVER` | `{"winnerId", "results": [{"playerId", "position"}]}` | Todos | Termina la partida. `results` va de 1.º a último |
| `GAME_STARTED` | `{"players": [playerId, ...]}` | Todos | Al crear la partida. Se guarda en el historial y va a Kafka, pero no se envía por WebSocket porque al crearse aún no hay conexiones |
| `CARD_DRAWN` | `{"playerId"}` | Solo, SixSeven | Un jugador robó. También cuando recibe cartas forzadas (+2, +4 o penalización de ¡SOLO!). No revela la carta |
| `CARD_PLAYED` | `{"playerId", "card"}` | Solo, Stop99 | Se jugó una carta |
| `COLOR_CHANGED` | `{"playerId", "color"}` | Solo | Se jugó un comodín |
| `DIRECTION_CHANGED` | `{"direction"}` | Solo, Stop99 | Cambió el sentido (`1` o `-1`) |
| `TURN_SKIPPED` | `{"playerId"}` | Solo, SixSeven | Un jugador pierde su turno (Solo: skip, +2, +4; SixSeven: congelado) |
| `SOLO` | `{"playerId"}` y `"early": true` si fue canto anticipado | Solo | Un jugador cantó ¡SOLO! (salvación o canto anticipado) |
| `SOLO_CAUGHT` | `{"playerId", "caughtBy"}` | Solo | Un jugador fue pillado sin cantar ¡SOLO! |
| `ELIMINATED` | `{"playerId", "reason"}` | Stop99 | Un jugador quedó eliminado: `OVER_99` o `CANNOT_PLAY_TWO` |
| `STOP99_DISCARD` | `{"playerId"}` | Stop99 | Descarte automático de una mano que solo tenía cartas `stop99-*` |
| `DOUBLE_PLAY_PENDING` | `{"targetPlayerId", "cardsToPlay": 2}` | Stop99 | El siguiente jugador debe jugar dos cartas |
| `ROUND_STARTED` | `{"round"}` | SixSeven | Empieza una ronda |
| `ROUND_ENDED` | `{"round", "scores": {playerId: puntaje}, "bonusTo": [playerId]}` | SixSeven | Termina una ronda |
| `PLAYER_STOOD` | `{"playerId"}` | SixSeven | Un jugador se plantó |
| `FROZEN` | `{"playerId", "byPlayerId"}` | SixSeven | Un jugador fue congelado |
| `MINUS_USED` | `{"byPlayerId", "targetPlayerId"}` | SixSeven | Se usó una carta Resta |
| `SECOND_CHANCE_USED` | `{"playerId"}` | SixSeven | Se usó una Second Chance para salvar una repetida |
| `PLAYER_BUSTED` | `{"playerId", "card"}` | SixSeven | Un jugador sacó una repetida y queda fuera de la ronda |
| `SEVEN_UNIQUE` | `{"playerId"}` | SixSeven | Un jugador reunió 7 números distintos |

Los puntajes finales no aparecen en el `GAME_OVER` del WebSocket, que solo trae el ganador y las posiciones. Esos
puntajes van en el evento `GameFinished` de Kafka.

## Eventos Kafka

El Game Engine **publica** eventos de integración con hechos públicos de las partidas, para que otros servicios
(Lobby, estadísticas, auditoría) reaccionen sin hablar con el motor. El motor **no consume** nada de Kafka: las
partidas se crean por `POST /api/games`.

Solo se publican cuando `MESSAGING=kafka`. Nunca incluyen manos, vistas, chat ni conexiones.

### Topics

| Topic | Eventos | Uso |
|---|---|---|
| `mucard.game.lifecycle` | `GameStarted`, `PlayerAbandoned`, `PlayerEliminated`, `GameFinished` | Pocos mensajes por partida |
| `mucard.game.activity` | `CardPlayed`, `TurnAdvanced` | Alto volumen: auditoría y analítica |

- **Clave del mensaje:** `gameId`. Los eventos de una partida van a la misma partición y llegan en orden dentro de cada topic.
- **Valor:** JSON UTF-8 con el envelope de abajo.
- **Header:** `eventType` con el nombre del evento, para filtrar sin deserializar.
- No hay orden garantizado **entre** los dos topics.
- El servicio no crea topics. El compose de desarrollo tiene `KAFKA_AUTO_CREATE_TOPICS_ENABLE=true`, así que
  se crean al primer mensaje con la configuración por defecto del broker.

### Envelope

```json
{
  "eventId": "g1:12",
  "type": "GameFinished",
  "version": 1,
  "gameId": "g1",
  "mode": "SOLO",
  "sequence": 12,
  "occurredAt": "2026-11-29T22:10:00.123Z",
  "payload": {}
}
```

| Campo | Descripción |
|---|---|
| `eventId` | `{gameId}:{sequence}`. Único y determinista: **úsalo para deduplicar** |
| `type` | Nombre del evento (tabla de abajo) |
| `version` | Versión del esquema. Hoy `1` |
| `gameId`, `mode` | Partida y juego (`SOLO`, `SIXSEVEN` o `STOP99`) |
| `sequence` | Contador de la partida (el mismo que ven los clientes por WebSocket). Puede tener saltos |
| `occurredAt` | ISO-8601 UTC con milisegundos. Todos los eventos de un mismo comando comparten el valor |
| `payload` | Contenido específico del evento |

### Catálogo

| Evento | Topic | Cuándo se emite | Juegos | Payload |
|---|---|---|---|---|
| `GameStarted` | lifecycle | Al crear la partida con `POST /api/games` (no al conectarse) | Todos | `{"players": [{"playerId", "username"}]}` en orden de asiento |
| `PlayerAbandoned` | lifecycle | Un jugador **activo** envía `LEAVE_GAME` | Todos | `{"playerId"}` |
| `PlayerEliminated` | lifecycle | Un jugador queda eliminado | Stop99 | `{"playerId", "reason"}` con `reason` = `OVER_99` o `CANNOT_PLAY_TWO` |
| `GameFinished` | lifecycle | Termina la partida | Todos | `{"winnerId", "endReason", "results": [{"playerId", "position", "score"}]}` |
| `CardPlayed` | activity | Se juega una carta | Solo, Stop99 | `{"playerId", "card"}` |
| `TurnAdvanced` | activity | Empieza el turno de un jugador | Todos | `{"playerId"}` |

- `GameFinished.endReason`: `ABANDONMENT` si el mismo comando incluyó un abandono que terminó la partida; si no, `NORMAL`.
- `GameFinished.results` incluye a todos los jugadores ordenados por `position` (1 = primero), también a quienes
  abandonaron o fueron eliminados.
- `GameFinished.results[].score`: el puntaje final **solo en SixSeven**. En Solo y Stop99 es `null`.
- `card` tiene la forma de la carta de la `view` (`cardId`, `color`, `type` y `value` si la carta lo tiene).

Ejemplo (`mucard.game.lifecycle`, clave `g1`):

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

### Garantías y cómo consumirlos

- **Al menos una vez:** un evento puede llegar más de una vez. Deduplica por `eventId`.
- **Orden:** garantizado por partida dentro de cada topic.
- **Best-effort:** si Kafka no responde (tiempo de espera de 2 s por evento), la partida sigue. Los eventos de ese
  lote no se publican y el error queda en el log. No hay outbox, así que esos eventos se pierden.
- **Compatibilidad:** se pueden agregar campos sin cambiar `version`. Ignora los campos y los `type` que no conozcas.
  Un cambio incompatible subirá `version`.
- **Dirección del broker:** desde el host `localhost:29092`; desde otro contenedor de `mucard-net`, `kafka:9092`.

Para ver los mensajes sin código: Kafka UI en `http://127.0.0.1:8085`, o:

```bash
docker exec mucard-kafka /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 --topic mucard.game.lifecycle --from-beginning
```

## Documentación Swagger, métricas y monitoreo

- **Swagger UI:** `http://127.0.0.1:8000/docs` (o `http://localhost:8000/docs` en desarrollo).
- **OpenAPI JSON:** `/openapi.json`.
- **Métricas:** `GET /metrics`, en formato Prometheus. El servicio **no define métricas propias**: expone las
  del proceso y del runtime de Python (`process_*`, `python_*`) de `prometheus-client`.
- **Monitoreo:** la carpeta `monitoring/` contiene su propio compose con Prometheus y Grafana. Requiere que
  `mucard-net` exista y que los servicios estén en esa red con sus nombres de Docker.

Prometheus (`monitoring/prometheus/prometheus.yml`) raspa cada 15 s:

| Job | Destino | Servicio |
|---|---|---|
| `game-engine` | `game-engine:8000/metrics` | Este servicio |
| `identity` | `identity:3001/metrics` | Identity |
| `lobby` | `sala-service:8082/metrics` | Lobby |

Arranque del stack:

```bash
cd monitoring
cp .env.example .env        # definir GRAFANA_ADMIN_PASSWORD (obligatoria; el compose falla si falta)
docker compose up -d
```

| Servicio | Dirección | Notas |
|---|---|---|
| Prometheus | `http://127.0.0.1:9090` | Retención de 15 días |
| Grafana | `http://127.0.0.1:3000` | Usuario `admin`; clave en `GRAFANA_ADMIN_PASSWORD`. Sin registro público |

Grafana se provisiona con la fuente de datos Prometheus (por defecto) y el dashboard **muCARD - Visión general**,
en la carpeta `muCARD`. Ese dashboard usa `up` y `process_resident_memory_bytes` (de todos los servicios), más
métricas de Identity (`auth_*`) y del Lobby (`http_server_requests_seconds_count`). Este servicio solo aporta
`up` y la memoria residente.

## Pruebas manuales

En la raíz del repositorio hay dos scripts sin dependencias (requieren Node 18+; para la conexión WebSocket
del primero, Node 22+). Necesitan Identity en marcha:

- `smoke-test.mjs`: registra dos usuarios en Identity, crea una partida en el Game Engine y muestra el primer
  mensaje del WebSocket del jugador 1. Uso: `node smoke-test.mjs [SOLO|SIXSEVEN|STOP99]`. Variables opcionales:
  `IDENTITY_URL`, `GAME_URL`, `INTERNAL_API_KEY`.
- `lobby-test.mjs`: flujo completo de una sala en el Lobby (crear, unirse, iniciar) y después crea la partida en el
  Game Engine con el id de la sala. Variables opcionales: `IDENTITY_URL`, `LOBBY_URL`, `GAME_URL`,
  `INTERNAL_API_KEY`, `SKIP_GAME`.

Para jugar a mano se puede usar cualquier cliente WebSocket (por ejemplo Postman, o `wscat`) con las URLs
y los mensajes de este README.

## Limitaciones conocidas

- **Un solo proceso por partida.** El lock de cada partida (`GameLocks`) y las conexiones WebSocket viven en
  memoria del proceso. Con varias réplicas no hay garantía de consistencia. Hoy el compose corre una sola instancia.
- **Persistencia en memoria** (`PERSISTENCE=memory`, por defecto en código): al reiniciar se pierden las partidas.
- **Valores no reconocidos:** `PERSISTENCE` y `MESSAGING` ignoran cualquier valor distinto de `mongo` y `kafka`,
  respectivamente, y usan memoria o `null` sin avisar.
- **`AUTH_MODE=dev` no tiene seguridad.** Y con `INTERNAL_API_KEY` vacía, `POST /api/games` no exige clave.
- **Kafka es best-effort, sin outbox.** Un fallo de Kafka puede dejar eventos sin publicar (quedan en el log).
- **`POST /api/games` es idempotente solo por `gameId`.** Si la partida ya existe, no compara modo ni jugadores.
- **Solo:** la regla `DRAW_FOUR_NOT_ALLOWED` existe, pero la restricción del +4 está desactivada
  (`RESTRICT_DRAW_FOUR = False`), así que hoy nunca se emite.
- **`GAME_NOT_STARTED`** no ocurre en la práctica: la partida se inicia en el mismo comando que la crea.
- **Integración con el Lobby pendiente:** según el comentario de `lobby-test.mjs`, el Lobby todavía no llama a
  `POST /api/games` al iniciar una sala; hoy lo hace ese script.
- **WebSocket fuera de OpenAPI:** Swagger no documenta el canal en tiempo real; el protocolo está solo en este README.
- `game-engine.yaml` contiene manifiestos de Kubernetes (ConfigMap, Deployment y Service). No los cubre esta guía.
