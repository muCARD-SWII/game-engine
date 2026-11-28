from ..shared.card import Card, CardType, Color


def build_solo_deck() -> list[Card]:
    """108 cartas: por color un 0, dos de 1-9, dos reversa, dos salto, dos +2; más 4 comodines y 4 +4."""
    cards: list[Card] = []
    for color in Color:
        c = color.value[0]  # r, b, g, y
        cards.append(Card(f"{c}0-1", CardType.NUMBER, color, 0))
        for n in range(1, 10):
            for k in (1, 2):
                cards.append(Card(f"{c}{n}-{k}", CardType.NUMBER, color, n))
        for ctype, tag in ((CardType.REVERSE, "rev"), (CardType.SKIP, "skip"), (CardType.DRAW_TWO, "draw2")):
            for k in (1, 2):
                cards.append(Card(f"{c}-{tag}-{k}", ctype, color))
    for k in range(1, 5):
        cards.append(Card(f"wild-{k}", CardType.WILD))
        cards.append(Card(f"wild4-{k}", CardType.WILD_DRAW_FOUR))
    return cards
