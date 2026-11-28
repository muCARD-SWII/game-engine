from ..shared.card import Card, CardType


def build_sixseven_deck() -> list[Card]:
    """Números 0..12 (el 0 y el 1 una vez; el n, n veces) = 79 cartas.
    Especiales: un grupo (Second Chance, Freeze, Resta, +1..+5, x2..x5) por cada 20 numéricas."""
    cards: list[Card] = []
    for n in range(0, 13):
        for k in range(1, max(1, n) + 1):
            cards.append(Card(f"n{n}-{k}", CardType.NUMBER, None, n))
    groups = max(1, round(len(cards) / 20))      # 79/20 ≈ 4 grupos
    for g in range(1, groups + 1):
        cards.append(Card(f"sc-{g}", CardType.SECOND_CHANCE))
        cards.append(Card(f"freeze-{g}", CardType.FREEZE))
        cards.append(Card(f"minus-{g}", CardType.MINUS))
        for n in range(1, 6):
            cards.append(Card(f"plus{n}-{g}", CardType.PLUS_N, None, n))
        for n in range(2, 6):
            cards.append(Card(f"x{n}-{g}", CardType.TIMES_N, None, n))
    return cards


def compute_turn_score(cards: list[Card]) -> int:
    """Suma numéricas + sumas (+n), luego multiplica por cada x n (en orden de robo)."""
    total = sum(c.value for c in cards if c.type in (CardType.NUMBER, CardType.PLUS_N))
    for c in cards:
        if c.type == CardType.TIMES_N:
            total *= c.value
    return total
