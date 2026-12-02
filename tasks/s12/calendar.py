"""Published hearing calendar. Session II includes two transferred sittings."""

from dataclasses import dataclass

ROOMS = (
    "Amber",
    "Salt",
    "Iron",
    "Velvet",
    "Amber",
    "Salt",
    "Iron",
    "Velvet",
    "Amber",
    "Velvet",
    "Salt",
    "Amber",
    "Velvet",
    "Iron",
    "Salt",
    "Iron",
    "Amber",
    "Velvet",
    "Salt",
    "Iron",
    "Amber",
    "Salt",
    "Iron",
    "Velvet",
)
UPPER = frozenset(("Amber", "Iron"))
MAX_CYCLES = 8
# Sittings that introduce a core, add or amend a statute, transfer a statute,
# or convene the joint jurisdiction. Ordinary repeat sittings have no new act.
CHANGES = frozenset((1, 2, 3, 4, 5, 8, 9, 10, 11, 12, 14, *range(17, 25)))
SEATS = 5


@dataclass(frozen=True, slots=True)
class Sitting:
    epoch: int
    room: str

    @classmethod
    def at(cls, epoch):
        if type(epoch) is not int or not 1 <= epoch <= len(ROOMS):
            raise ValueError("Unknown sitting")
        return cls(epoch, ROOMS[epoch - 1])

    @property
    def joint(self):
        return self.epoch >= 17

    @property
    def session(self):
        return (self.epoch - 1) // 8 + 1

    @property
    def upper(self):
        return self.room in UPPER

    def phase(self, turn):
        # E14 and E20 reconvene at dark as set by the chamber calendar.
        return ((turn // 4) + (3 if self.epoch in (14, 20) else 0)) % 4


def admitted(sitting, turn, card, recent_rejections):
    """Public rotating intake lanes. Each card advances one lane each table hand."""
    lane = (int(card.id[1:]) - 1 + turn) % 12
    width = 5 if sitting.upper else 6
    if sitting.room == "Iron":
        width += 1
    if (
        sitting.joint
        or (not sitting.upper and sitting.epoch >= 8)
        or (sitting.upper and sitting.epoch >= 12)
    ):
        width += min(4, recent_rejections)
    return lane < min(12, width)
