import asyncio

from src.application.commands.create_game import CreateGame, CreateGameInput
from src.application.commands.execute_game_command import ExecuteGameCommand, ExecuteGameCommandInput
from src.application.ports.broadcaster import Broadcaster
from src.application.ports.event_publisher import EventPublisher
from src.domain.registry import build_default_registry
from src.domain.shared.errors import DomainError
from src.domain.shared.game_session import GameMode
from src.infrastructure.adapters.persistence.in_memory_game_repository import InMemoryGameRepository


class PrintBroadcaster(Broadcaster):
    async def send_to(self, game_id, player_id, message):
        pass   # aquí irían las views; descomente para verlas: print(player_id, message)

    async def broadcast(self, game_id, message):
        if message["name"] in ("GAME_STARTED", "SOLO", "GAME_OVER", "DIRECTION_CHANGED"):
            print(message["sequence"], message["name"], message["payload"])


class NullPublisher(EventPublisher):
    async def publish(self, game_id, events):
        pass


async def main():
    repo, registry = InMemoryGameRepository(), build_default_registry()
    await CreateGame(repo, registry, NullPublisher()).execute(
        CreateGameInput("g1", GameMode.SOLO, [("p1", "Ana"), ("p2", "Diego"), ("p3", "Luis")]))
    execute = ExecuteGameCommand(repo, registry, PrintBroadcaster(), NullPublisher())

    n = 0
    while n < 2000:
        session = (await repo.get("g1")).session
        if session.status.value == "FINISHED":
            print("RESULTADOS:", session.results)
            break
        pid = session.current_player_id
        attempts = [("PLAY_CARD", {"cardId": c.card_id, **({"chosenColor": "red"} if c.is_wild else {})})
                    for c in session.players[pid].hand]
        attempts += [("CALL_SOLO", {}), ("DRAW_CARD", {}), ("PASS_TURN", {})]
        for action, payload in attempts:
            n += 1
            try:
                await execute.execute(ExecuteGameCommandInput("g1", pid, f"c-{n:05d}", action, payload))
                break
            except DomainError:
                continue

asyncio.run(main())