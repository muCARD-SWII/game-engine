from ..shared.card import Card, CardType

STOP99_COPIES = 6   # debe haber >= 4 para que exista el descarte masivo


def build_stop99_deck() -> list[Card]:
    """Números 0-10 x4 (44) + Reversa x2 + (-1..-9) x1 + Bota 2 x2 + Stop99 x6 = 63 cartas."""
    cards: list[Card] = []
    for n in range(0, 11):
        for k in range(1, 5):
            cards.append(Card(f"n{n}-{k}", CardType.NUMBER, None, n))
    for k in (1, 2):
        cards.append(Card(f"reverse-{k}", CardType.REVERSE))
        cards.append(Card(f"bota2-{k}", CardType.DOUBLE_PLAY))
    for n in range(1, 10):
        cards.append(Card(f"minus-{n}", CardType.SUBTRACT, None, n))
    for k in range(1, STOP99_COPIES + 1):
        cards.append(Card(f"stop99-{k}", CardType.STOP99))
    return cards
