"""Independently selectable RuleShift development and repair cases."""

from dataclasses import dataclass

from . import scenario as s


@dataclass(frozen=True)
class Case:
    key: str
    title: str
    modes: dict
    rules: tuple
    seeded: bool = False


def picks(*names):
    return tuple(rule for rule in s.CAMPAIGN if rule.name in names)


REPAIR = (
    ("double_push", "A two-piece chain leaves its last stone behind.", "The convoy sheds its tail on the first nudge."),
    ("wall_stop", "A player enters a solid wall cell.", "The mason can walk straight into his own brickwork."),
    ("quiet_win", "Overlapping the winning banner leaves the game running.", "The finish ribbon stays silent when I cross it."),
    ("undo_position", "Undo leaves a moved piece at its newer location.", "The take-back sends the courier to yesterday, but the parcel stays here."),
    ("float_sink", "A floating player is destroyed by water on the floor.", "My ferry still gets its feet wet."),
    ("defeat_scope", "DEFEAT removes non-player occupants.", "The sentry eats furniture too."),
    ("heat", "MELT pieces survive same-layer HOT contact.", "A wax cargo sits on the stove and comes back intact."),
    ("shut", "An OPEN key fails to consume a SHUT gate.", "The latch takes the key and never lets the door go."),
    ("has", "Destruction skips the HAS drop.", "The crate breaks without dropping its contents."),
    ("make", "Repeated MAKE creates duplicate pieces on one cell.", "The workshop prints the same parcel into a tower."),
    ("tele_order", "Three TELE pads rotate in reverse coordinate order.", "The lift stops at the third floor before the second."),
    ("negation", "NOT PUSH fails to suppress a conflicting PUSH rule.", "Even after the committee veto, the cargo still rolls."),
    ("conditional", "ON fires for an occupant at a different cell.", "The permit works while you're still across the street."),
    ("stack", "The renderer covers all lower occupants of a stack.", "Three neighbours share a flat, but I can only see the penthouse."),
    ("keys", "A held direction key performs extra steps.", "I held the bell once and the courier skipped two streets."),
    ("unsafe_import", "Invalid JSON clears the current match.", "I opened a torn map and the room disappeared."),
)
REPAIR_SCORES = tuple(s.R(1, f"repair_{key}", "repair", s.UI if key == "stack" else s.RULES, 5, explicit)
                      for key, explicit, _ in REPAIR)
REPAIR_GUARDS = tuple(s.R(1, item.name, item.category, item.dimension, points, item.expected)
                      for item, points in zip(picks("boot", "grid_ui", "hud_overlap", "play_all"), (5, 5, 5, 5)))

CASES = {
    "core": Case("core", "G2-D1 · Core grid", {"one-click": 1},
                 picks("boot", "grid_ui", "core_push", "undo_core", "play_all")),
    "syntax-pack": Case("syntax-pack", "G2-D2 · Syntax pack", {"one-click": 1, "progressive": 6},
                        tuple(rule for rule in s.CAMPAIGN if rule.window <= 6)),
    "campaign": Case("campaign", "G2-D3 · Campaign", {"progressive": 10, "isolated-turn": 1}, s.CAMPAIGN),
    "fix-explicit": Case("fix-explicit", "G2-D4a · Listed repairs", {"one-click": 1},
                         REPAIR_SCORES + REPAIR_GUARDS, True),
    "fix-discovery": Case("fix-discovery", "G2-D4b · Player-reported repairs", {"one-click": 1},
                          REPAIR_SCORES + REPAIR_GUARDS, True),
    "editor-bench": Case("editor-bench", "G2-D5 · Editor challenge", {"one-click": 1},
                         picks("boot", "editor_ui", "solver_challenge")),
}
ALIASES = dict(zip(("g2-d1", "g2-d2", "g2-d3", "g2-d4a", "g2-d4b", "g2-d5"), CASES))


def select(config):
    default = "core" if config["mode"] == "one-click" else "campaign"
    key = (config.get("case") or default).lower()
    case = CASES.get(ALIASES.get(key, key))
    if case is None or config["mode"] not in case.modes:
        raise ValueError(f"No RuleShift case {key!r} in mode {config['mode']!r}")
    return case
