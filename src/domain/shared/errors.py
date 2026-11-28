"""Errores de dominio. Los códigos coinciden 1:1 con la sección ERRORS del protocolo WebSocket."""
from enum import Enum


class ErrorCode(str, Enum):
    # --- Generales que resuelve el dominio ---
    UNKNOWN_ACTION = "UNKNOWN_ACTION"
    INVALID_PAYLOAD = "INVALID_PAYLOAD"
    NOT_IN_GAME = "NOT_IN_GAME"
    GAME_NOT_STARTED = "GAME_NOT_STARTED"
    GAME_FINISHED = "GAME_FINISHED"
    PLAYER_ELIMINATED = "PLAYER_ELIMINATED"
    NOT_YOUR_TURN = "NOT_YOUR_TURN"
    ACTION_NOT_ALLOWED_IN_MODE = "ACTION_NOT_ALLOWED_IN_MODE"
    CARD_NOT_IN_HAND = "CARD_NOT_IN_HAND"
    INVALID_TARGET = "INVALID_TARGET"

    # --- Generales que resuelve el adaptador / la capa de aplicación (no el dominio) ---
    MALFORMED_MESSAGE = "MALFORMED_MESSAGE"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    ROOM_NOT_FOUND = "ROOM_NOT_FOUND"
    COMMAND_ID_REUSED = "COMMAND_ID_REUSED"
    INVALID_SEQUENCE = "INVALID_SEQUENCE"
    RATE_LIMITED = "RATE_LIMITED"
    INTERNAL_ERROR = "INTERNAL_ERROR"

    # --- SixSeven ---
    PLAYER_ALREADY_STOOD = "PLAYER_ALREADY_STOOD"
    PLAYER_FROZEN = "PLAYER_FROZEN"
    NO_FREEZE_AVAILABLE = "NO_FREEZE_AVAILABLE"
    NO_MINUS_AVAILABLE = "NO_MINUS_AVAILABLE"
    TARGET_NOT_ELIGIBLE = "TARGET_NOT_ELIGIBLE"

    # --- Solo ---
    CARD_NOT_PLAYABLE = "CARD_NOT_PLAYABLE"
    COLOR_REQUIRED = "COLOR_REQUIRED"
    COLOR_NOT_ALLOWED = "COLOR_NOT_ALLOWED"
    INVALID_COLOR = "INVALID_COLOR"
    ALREADY_DRAWN = "ALREADY_DRAWN"
    MUST_DRAW_BEFORE_PASS = "MUST_DRAW_BEFORE_PASS"
    ONLY_DRAWN_CARD_PLAYABLE = "ONLY_DRAWN_CARD_PLAYABLE"
    SOLO_NOT_APPLICABLE = "SOLO_NOT_APPLICABLE"
    DRAW_FOUR_NOT_ALLOWED = "DRAW_FOUR_NOT_ALLOWED"

    # --- Stop99 ---
    STOP99_CARD_NOT_PLAYABLE = "STOP99_CARD_NOT_PLAYABLE"


class DomainError(Exception):
    """Una regla del juego fue violada. El comando se rechaza y el estado NO cambia."""

    def __init__(self, code: ErrorCode, message: str = ""):
        self.code = code
        self.message = message or code.value
        super().__init__(f"{code.value}: {self.message}")
