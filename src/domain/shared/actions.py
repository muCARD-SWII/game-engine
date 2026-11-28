class Action:
    """Nombres de `action` del protocolo. RESYNC (y CHAT) los intercepta la capa de aplicación."""
    DRAW_CARD = "DRAW_CARD"
    PLAY_CARD = "PLAY_CARD"
    PASS_TURN = "PASS_TURN"
    CALL_SOLO = "CALL_SOLO"
    STAND = "STAND"
    USE_FREEZE = "USE_FREEZE"
    USE_MINUS = "USE_MINUS"
    LEAVE_GAME = "LEAVE_GAME"
    RESYNC = "RESYNC"


KNOWN_ACTIONS = {v for k, v in vars(Action).items() if not k.startswith("_")}
