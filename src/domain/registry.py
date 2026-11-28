from .shared.game_rules import GameRules
from .shared.game_session import GameMode
from .sixseven.rules import SixSevenRules
from .solo.rules import SoloRules
from .stop99.rules import Stop99Rules


class RulesRegistry:
    """Registro de estrategias: GameMode -> GameRules. Las reglas no tienen estado, se reutilizan."""

    def __init__(self) -> None:
        self._rules: dict[GameMode, GameRules] = {}

    def register(self, rules: GameRules) -> None:
        self._rules[rules.mode] = rules

    def get(self, mode: GameMode) -> GameRules:
        try:
            return self._rules[mode]
        except KeyError:
            raise ValueError(f"Modo de juego no registrado: {mode}")


def build_default_registry() -> RulesRegistry:
    registry = RulesRegistry()
    for rules in (SoloRules(), SixSevenRules(), Stop99Rules()):
        registry.register(rules)
    return registry
