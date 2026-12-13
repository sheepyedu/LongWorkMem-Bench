"""The public physical pack. Every combination in the catalogue names one card."""

from dataclasses import dataclass

HOUSES = ("Sun", "Tide", "Iron", "Thorn")
SEALS = ("Hollow", "Solid", "Double")
WEIGHTS = ("Light", "Heavy")
PHASES = ("Waxing", "Full", "Waning", "Dark")
SEATS = ("South", "Aurelia", "Bram", "Corvus", "Delia")
TAGS = ("none", "salute", "mirror", "tax", "reverse")
VERDICTS = ("accept", "reject_card", "penalty_protocol")
PRIMES = frozenset((2, 3, 5, 7, 11))
COMPOSITES = frozenset((4, 6, 8, 9, 10, 12))


@dataclass(frozen=True, slots=True)
class Card:
    id: str
    rank: int
    house: str
    seal: str
    weight: str

    @property
    def prime(self):
        return self.rank in PRIMES

    @property
    def face(self):
        return self.rank >= 10


def catalogue():
    pack = []
    for index in range(84):
        rank = index // 7 + 1
        house = HOUSES[index % 4]
        seal = SEALS[index % 3]
        weight = WEIGHTS[(index // 12 + index // 4 + index % 2) % 2]
        pack.append(Card(f"C{index + 1:02}", rank, house, seal, weight))
    return tuple(pack)


PACK = catalogue()
BY_ID = {card.id: card for card in PACK}
