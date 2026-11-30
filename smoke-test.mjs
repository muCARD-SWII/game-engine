// Prueba de humo Identity -> Game Engine (Node 18+, sin dependencias).
//
//   node smoke-test.mjs            # partida SOLO
//   node smoke-test.mjs SIXSEVEN   # o STOP99
//
// Hace: registra 2 usuarios en Identity (recibe un JWT RS256 cada uno),
// crea una partida en Game Engine con sus userId y, si tu Node trae WebSocket
// (Node 22+), conecta al jugador 1 con su JWT y muestra el primer mensaje.
// Siempre imprime los comandos wscat para jugar a mano.
//
// Variables opcionales: IDENTITY_URL, GAME_URL, INTERNAL_API_KEY

const IDENTITY = process.env.IDENTITY_URL ?? 'http://localhost:3001';
const GAME = process.env.GAME_URL ?? 'http://localhost:8000';
const KEY = process.env.INTERNAL_API_KEY ?? '';
const MODE = (process.argv[2] ?? 'SOLO').toUpperCase();
const run = Date.now().toString(36);

async function call(method, url, body, headers = {}) {
  const res = await fetch(url, {
    method,
    headers: { 'Content-Type': 'application/json', ...headers },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  if (!res.ok) throw new Error(`${method} ${url} -> ${res.status} ${text}`);
  return text ? JSON.parse(text) : {};
}

async function register(label) {
  const r = await call('POST', `${IDENTITY}/auth/register`, {
    email: `${label.toLowerCase()}-${run}@mucard.test`,
    password: 'Passw0rd!2026',
    nickname: `${label}${run}`.slice(0, 20),
  });
  return { token: r.token, userId: r.user.userId, nickname: r.user.nickname };
}

function firstMessage(url) {
  return new Promise((resolve) => {
    const ws = new WebSocket(url);
    const timer = setTimeout(() => { ws.close(); resolve('sin respuesta en 5 s'); }, 5000);
    ws.onmessage = (ev) => {
      clearTimeout(timer);
      const m = JSON.parse(ev.data);
      ws.close();
      resolve(m.type === 'error' ? `error ${m.code}` : `${m.type} (sequence ${m.sequence})`);
    };
    ws.onerror = () => { clearTimeout(timer); resolve('error de conexion'); };
  });
}

try {
  console.log(`1) Registrando 2 usuarios en ${IDENTITY} ...`);
  const p1 = await register('Ana');
  const p2 = await register('Diego');
  console.log(`   ${p1.nickname} -> ${p1.userId}`);
  console.log(`   ${p2.nickname} -> ${p2.userId}`);

  const gameId = `g-${run}`;
  console.log(`2) Creando partida ${gameId} (${MODE}) en ${GAME} ...`);
  const created = await call('POST', `${GAME}/api/games`, {
    gameId,
    mode: MODE,
    players: [p1, p2].map((p) => ({ playerId: p.userId, username: p.nickname })),
  }, KEY ? { 'X-Internal-Key': KEY } : {});
  console.log('   ', JSON.stringify(created));

  const wsBase = GAME.replace(/^http/, 'ws');
  const url1 = `${wsBase}/ws/games/${gameId}?token=${p1.token}`;
  const url2 = `${wsBase}/ws/games/${gameId}?token=${p2.token}`;

  if (typeof WebSocket !== 'undefined') {
    console.log('3) Conectando al jugador 1 por WebSocket con su JWT ...');
    console.log('   Primer mensaje:', await firstMessage(url1));
  } else {
    console.log('3) Tu Node no trae WebSocket (hace falta Node 22+): usa los comandos de abajo.');
  }

  console.log('\nPara jugar a mano (una terminal por jugador):');
  console.log(`  npx -y wscat -c "${url1}"`);
  console.log(`  npx -y wscat -c "${url2}"`);
  console.log('\nMensaje de ejemplo:');
  console.log('  {"type":"command","commandId":"c-1","action":"DRAW_CARD"}');
} catch (err) {
  console.error('\nFALLO:', err.message);
  process.exit(1);
}
