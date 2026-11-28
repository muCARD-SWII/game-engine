from typing import Optional

from .errors import DomainError, ErrorCode


def validate_payload(payload: Optional[dict], required: Optional[dict] = None,
                     optional: Optional[dict] = None) -> dict:
    """Valida forma del payload: campos faltantes, tipo incorrecto o campos de más -> INVALID_PAYLOAD."""
    required, optional = required or {}, optional or {}
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise DomainError(ErrorCode.INVALID_PAYLOAD, "payload debe ser un objeto")
    extra = set(payload) - set(required) - set(optional)
    if extra:
        raise DomainError(ErrorCode.INVALID_PAYLOAD, f"campos de más: {sorted(extra)}")
    for key, typ in required.items():
        if key not in payload or not isinstance(payload[key], typ):
            raise DomainError(ErrorCode.INVALID_PAYLOAD, f"falta o es inválido: {key}")
    for key, typ in optional.items():
        if payload.get(key) is not None and not isinstance(payload[key], typ):
            raise DomainError(ErrorCode.INVALID_PAYLOAD, f"tipo inválido: {key}")
    return payload
