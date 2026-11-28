from dataclasses import dataclass

from ..domain.shared.errors import DomainError
from ..domain.shared.events import DomainEvent


@dataclass(frozen=True)
class SequencedEvent:
    sequence: int
    event: DomainEvent


def event_envelope(e: SequencedEvent) -> dict:
    return {"type": "event", "sequence": e.sequence, "name": e.event.name, "payload": e.event.payload}


def view_envelope(sequence: int, ack_command_id: str | None, payload: dict) -> dict:
    return {"type": "view", "sequence": sequence, "ackCommandId": ack_command_id, "payload": payload}


def error_envelope(command_id: str | None, err: DomainError) -> dict:
    return {"type": "error", "commandId": command_id, "code": err.code.value, "message": err.message}