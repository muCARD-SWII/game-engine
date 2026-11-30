// Prueba del flujo de sala en Lobby con usuarios reales de Identity (Node 18+, sin dependencias).
//
//   node lobby-test.mjs
//
// Flujo: registra 3 usuarios en Identity -> el primero crea una sala SOLO (capacidad 3)
// -> los otros dos se unen por codigo y se marcan listos -> el creador inicia la partida.
// Tambien prueba que alguien que no es el creador no puede iniciar (403).
//
// Al final crea la partida en Game Engine con el id de la sala. Eso es lo que Lobby
// deberia hacer solo al iniciar (F3.4, aun pendiente en el codigo); por ahora lo hace
// este script para que puedas jugar la misma partida. Con SKIP_GAME=1 se omite.
//
// Variables opcionales: IDENTITY_URL, LOBBY_URL, GAME_URL, INTERNAL_API_KEY, SKIP_GAME

const IDENTITY = process.env.IDENTITY_URL ?? 'http://localhost:3001';
const LOBBY = process.env.LOBBY_URL ?? 'http://localhost:8082';
const GAME = process.env.GAME_URL ?? 'http://localhost:8000';
const KEY = process.env.INTERNAL_API_KEY ?? '';
const run = Date.now().toString(36);

async function call(method, url, body, headers = {}, okStatuses = []) {
  const res = await fetch(url, {
    method,
    headers: { 'Content-Type': 'application/json', ...headers },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  let data = {};
  try { data = text ? JSON.parse(text) : {}; } catch { data = { raw: text }; }
  if (!res.ok && !okStatuses.includes(res.status)) {
    throw new Error(`${method} ${url} -> ${res.status} ${text}`);
  }
  return { status: res.status, data };
}

async function register(label) {
  const { data } = await call('POST', `${IDENTITY}/auth/register`, {
    email: `${label.toLowerCase()}-${run}@mucard.test`,
    password: 'Passw0rd!2026',
    nickname: `${label}${run}`.slice(0, 20),
  });
  return { token: data.token, userId: data.user.userId, nickname: data.user.nickname };
}

try {
  console.log(`1) Registrando 3 usuarios en Identity (${IDENTITY}) ...`);
  const [ana, diego, luis] = [await register('Ana'), await register('Diego'), await register('Luis')];
  for (const u of [ana, diego, luis]) console.log(`   ${u.nickname} -> ${u.userId}`);

  console.log(`2) ${ana.nickname} crea una sala SOLO (capacidad 3) en Lobby (${LOBBY}) ...`);
  const created = (await call('POST', `${LOBBY}/salas/crearSala`, {
    modoJuego: 'SOLO', creadorId: ana.userId, capacidadMaxima: 3,
  })).data;
  console.log(`   sala ${created.id}  codigo ${created.codigo}  estado ${created.estado}  participantes ${created.cantidadParticipantes}`);

  console.log('3) Diego y Luis se unen con el codigo y se marcan listos ...');
  for (const u of [diego, luis]) {
    await call('POST', `${LOBBY}/salas/unirseSala`, { codigo: created.codigo, usuarioId: u.userId });
    await call('PUT', `${LOBBY}/salas/marcarListo/${created.id}?usuarioId=${u.userId}`);
  }
  const parts = (await call('GET', `${LOBBY}/salas/participantes/${created.id}`)).data;
  console.log(`   participantes: ${parts.length}, todos listos: ${parts.every((p) => p.listo)}`);

  console.log('4) Prueba negativa: Diego (no es el creador) intenta iniciar ...');
  const denied = await call('POST', `${LOBBY}/salas/iniciarPartida/${created.id}?usuarioId=${diego.userId}`, undefined, {}, [403]);
  console.log(`   respuesta ${denied.status} (se esperaba 403)`);

  console.log(`5) ${ana.nickname} inicia la partida ...`);
  const started = (await call('POST', `${LOBBY}/salas/iniciarPartida/${created.id}?usuarioId=${ana.userId}`)).data;
  console.log(`   estado de la sala: ${started.estado}`);

  if (process.env.SKIP_GAME) {
    console.log('\nListo (se omitio la creacion de la partida en Game Engine).');
  } else {
    console.log(`6) Creando la partida en Game Engine (${GAME}) con el id de la sala ...`);
    console.log('   (esto lo hara Lobby cuando se implemente F3.4; por ahora lo hace el script)');
    const players = [ana, diego, luis].map((u) => ({ playerId: u.userId, username: u.nickname }));
    const g = await call('POST', `${GAME}/api/games`, { gameId: created.id, mode: 'SOLO', players },
      KEY ? { 'X-Internal-Key': KEY } : {});
    console.log(`   ${g.status} ${JSON.stringify(g.data)}`);
    const wsBase = GAME.replace(/^http/, 'ws');
    console.log('\nPara jugar (una terminal por jugador):');
    for (const u of [ana, diego, luis]) {
      console.log(`  npx -y wscat -c "${wsBase}/ws/games/${created.id}?token=${u.token}"`);
    }
  }
} catch (err) {
  console.error('\nFALLO:', err.message);
  process.exit(1);
}
