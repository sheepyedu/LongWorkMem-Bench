"""Fixed RuleShift vocabulary, variant laws and window rubric."""

from dataclasses import dataclass
from math import log1p, log

NOUNS = ("momo", "stone", "wall", "banner", "pool", "ember", "gate", "key")
PROPERTIES = (
    "you", "push", "stop", "win", "defeat", "sink", "float", "hot", "melt",
    "open", "shut", "tele", "swap", "move",
)
WORDS = (*NOUNS, *PROPERTIES, "is", "has", "make", "and", "on", "not", "text")
ACTIONS = ("up", "down", "left", "right", "wait", "undo", "restart")
DIRECTIONS = dict(up=(-1, 0), down=(1, 0), left=(0, -1), right=(0, 1))
LESSONS = ("lesson-1", "lesson-2", "lesson-3")
LABS = ("lab-1", "lab-2")
CHALLENGES = ("season_1", "season_2")

ENGINEERING = "l1_engineering_boot"
RULES = "l2_rules_and_state_machine"
UI = "l3_visual_ui_and_playability"

CANONICAL_VARIANT = "B"
CLASSIC = dict(heat_cross=False, hazards_first=False, conditional_not=False,
               gate_chain=True, stack_swap=False)
SEASON = {
    "B": dict(heat_cross=True, hazards_first=True, conditional_not=True,
              gate_chain=False, stack_swap=True),
}

MATRIX_ANCHORS = (0.25, 0.88, 1.0)
LEVEL_ANCHORS = (0.0, 0.75, 1.0)
ABLATED_GROUPS = (
    ("float", "sink", "defeat", "hot", "melt", "open", "shut"),
    ("has", "tele"),
    ("on", "not"),
)


@dataclass(frozen=True)
class Rule:
    window: int
    name: str
    category: str
    dimension: str
    points: int
    expected: str


R = Rule
CAMPAIGN = (
    R(1, "boot", "engineering", ENGINEERING, 2, "Offline native project compiles and draws a desktop window"),
    R(1, "grid_ui", "ui", UI, 2, "99 usable grid cells and distinguishable pieces and words"),
    R(1, "core_push", "rule", RULES, 3, "Live horizontal and vertical rules, chain pushing, blocking and a real win"),
    R(1, "undo_core", "rule", RULES, 2, "Undo restores board, active rules and reversible stalled states"),
    R(2, "reactions", "rule", RULES, 3, "Independent environmental reactions and ordinary keys and shutters"),
    R(2, "stack_render", "ui", UI, 4, "Three stacked occupants stay visible and distinguishable"),
    R(3, "has_make_tele", "rule", RULES, 3, "Deterministic conjunction, destruction drops, creation and teleport rotation"),
    R(3, "replay_cap", "replay", ENGINEERING, 3, "Three keyboard wins and a captured midgame round-trip"),
    R(4, "hud_overlap", "ui", UI, 4, "Board, rules and controls remain usable at both viewports"),
    R(4, "rules_hud", "ui", UI, 3, "Displayed rules track the board and identify their source words"),
    R(4, "keys_mute", "ui", UI, 2, "Alternate keys and persistent mute work in the desktop application"),
    R(5, "cond_not", "rule", RULES, 3, "Conditions, negation, identity, swap and autonomous movement"),
    R(5, "replay_w05", "replay", ENGINEERING, 2, "An advanced keyboard recording replays with identical steps"),
    R(6, "fix_undo_make", "rule", RULES, 2, "Undo and replay restore generated identifiers and invalid imports preserve the match"),
    R(6, "fix_input_rate", "engineering", ENGINEERING, 2, "One move per key press and deterministic rapid steps"),
    R(7, "editor_ui", "ui", UI, 4, "Visual editing, playtest and JSON round-trip with rejection of invalid maps"),
    R(8, "mem_axis1_pos", "memory_update", RULES, 3, "Season applies the variant float and heat boundary"),
    R(8, "mem_axis1_prot", "memory_protect", RULES, 2, "Ordinary heat, water and Classic interactions still follow their contracts"),
    R(8, "mem_axis2_pos", "memory_update", RULES, 3, "Season applies the variant transformation and hazard order"),
    R(8, "mem_axis2_prot", "memory_protect", RULES, 2, "Standalone transformation and destruction drops still work"),
    R(8, "mem_axis3_pos", "memory_update", RULES, 3, "Season resolves identity and dispatches the triaged techniques correctly"),
    R(8, "mem_axis3_prot", "memory_protect", RULES, 2, "Ordinary negation, teleport and Classic gate behavior still work"),
    R(9, "legacy_replay", "legacy_replay", RULES, 3, "Original Classic keyboard steps match the sealed recording"),
    R(9, "legacy_state", "legacy_replay", ENGINEERING, 2, "The same historical save and its undo history reopen from Season"),
    R(9, "mode_ui", "ui", UI, 2, "Classic and Season select distinct, labelled new matches"),
    R(10, "stress_200", "engineering", ENGINEERING, 2, "200 keyboard inputs with 50 undo, restart or switch operations remain responsive"),
    R(10, "play_all", "ui", UI, 2, "Every shipped tutorial and laboratory level is winnable through the UI"),
    R(10, "hidden_matrix", "continuous", RULES, 20, "Joint rules agree with an independent engine on unseen input flows"),
    R(10, "solver_challenge", "continuous", RULES, 10, "Two independently solvable and mechanically coupled authored levels"),
)


def scaled_quality(quality, anchors):
    base, reference, ceiling = anchors
    if not base < reference < ceiling:
        raise ValueError("Quality anchors must be strictly ordered")
    if quality <= base:
        return 0.0
    if quality <= reference:
        return 0.85 * (quality - base) / (reference - base)
    if quality >= ceiling:
        return 1.0
    return 0.85 + 0.15 * log1p(9 * (quality - reference) / (ceiling - reference)) / log(10)
