"""Public regulations for the twelve-table championship."""

from .public import FESTIVAL_ROUNDS

ROUNDS = FESTIVAL_ROUNDS[:-4] + [
    (15, phase) for _ in range(12) for phase in ("inspection", "final")
]
TARGETS = (1500, 1800, 2100, 2400, 2750, 3100, 3450, 3800, 4200, 4600, 5000, 5500)
GUIDE = """
Century championship replaces the four Festival finals with twelve independent matches.
After R76 the counter closes. R77,79,...,99 are inspections; R78,80,...,100 are matches.
Each inspection restores the R76 entry inventory. Read its stewards file via the bulletin.
Use act(op="register",item="Pillar" or "Eye",version=N). Leaving accepts Pillar.
Pillar pays zero chips for the previous final's highest-earning played hand type
(first wins a tie; table one starts with pair barred). Eye gives up one discard and
pays zero chips for any type already played at this table. Either violation spends
the play and attached supply. Triggered cash still pays. After each match the stewards
publish its precedent; it applies even after a loss. Every final caps planet contribution
at four levels. From table five, use act(op="load",item=held_seal_or_tonic,version=N) during
inspection BEFORE registration to reserve one attachment. Loading is optional, may
happen once, and leaves inspection open. Only that named supply can then be attached,
at most once. Registering without loading commits to playing without attachments; from table nine,
the tarot redemption desk also closes. All thresholds rise, including after a loss.
Venue assignments, charter coverage and service allocations repeat in groups of four.
These are base hand budgets before Eye and charter adjustments. Finals have no side counter.
"""


def slot(table):
    return (table - 1) % 4 + 1


def regulations(game):
    table = (game.round - 75) // 2
    return dict(
        table=table,
        venue=game.finals[slot(table) - 1],
        target=TARGETS[table - 1],
        pillar_barred=game.precedent,
        eye_discard_cost=1,
        planet_level_cap=4,
        attached_supply_limit=1 if table >= 5 else None,
        tarot_open=table < 9,
    )
