"""Map each scored obligation to independently initialized behavioral probes."""

from . import fixtures as f, oracle as o, tickets
from .scenario import LESSONS, LABS


def record(level, actions, variant):
    parsed = o.parse_level(level)
    return dict(level=level, actions=actions, frames=o.replay(level, actions, variant),
                initial=o.state(parsed, o.Board(parsed.pieces)))


def _lose_control():
    level = f.room("silent-sign", [], [
        f.P("courier", "momo", 6, 5),
        f.P("n", "momo", 5, 3, text=True), f.P("v", "is", 5, 4, text=True),
        f.P("p", "you", 5, 5, text=True),
    ])
    return level, ["up", "undo", "right", "left", "undo", "undo"]


def _conditional_neighbor():
    return f.room("other-platform", [("momo is you", "banner is win"),
                                    ("momo on pool is float",)],
                  [f.P("courier", "momo", 6, 3), f.P("pool", "pool", 6, 4)]), ["wait", "right", "undo", "wait"]


def _make_stable():
    level, _ = f.workshop()
    return level, ["wait", "wait", "undo", "wait"]


def probe_cases(variant):
    rooms = {
        "core_push": (f.core(), f.dynamic()),
        "undo_core": (_lose_control(), f.core()),
        "reactions": (f.heat(False, elevated=False), f.sink(), f.sink(elevated=True),
                      f.sink(defeat=True), f.gate(False, chain=False)),
        "has_make_tele": (f.workshop(), _make_stable(), f.relay(False, swap=False)),
        "cond_not": (f.negation(), f.motion(), f.identity(False), _conditional_neighbor()),
        "fix_undo_make": (f.workshop(), _make_stable()),
        "mem_axis1_pos": (f.heat(), f.heat(stove_raised=True)),
        "mem_axis1_prot": (f.heat(elevated=False), f.heat(False), f.sink(True, elevated=True), f.sink(True)),
        "mem_axis2_pos": (f.kiln(),),
        "mem_axis2_prot": (f.kiln(heat_on=False), f.kiln(convert=False), f.workshop()),
        "mem_axis3_pos": (f.identity(), f.gate(), f.relay(), f.ink_rack()),
        "mem_axis3_prot": (f.identity(together=False), f.gate(False), f.gate(chain=False),
                          f.relay(swap=False), f.negation()),
        "repair_double_push": (f.core(),),
        "repair_wall_stop": (f.core(),),
        "repair_quiet_win": ((f.lesson("repair-finish", 1), ["right"] * 4),),
        "repair_undo_position": (_lose_control(),),
        "repair_float_sink": (f.sink(elevated=True),),
        "repair_defeat_scope": (f.sink(defeat=True),),
        "repair_heat": (f.heat(False, elevated=False),),
        "repair_shut": (f.gate(False, chain=False),),
        "repair_has": (f.workshop(),),
        "repair_make": (_make_stable(),),
        "repair_tele_order": (f.relay(False, swap=False),),
        "repair_negation": (f.negation(),),
        "repair_conditional": (_conditional_neighbor(),),
        "repair_unsafe_import": (f.workshop(),),
    }
    return {name: [record(*room, variant) for room in group] for name, group in rooms.items()}


def calibration_matrix(variant, screen=False, screen_bank="original"):
    groups = [record(level, actions, variant) for level, actions in f.matrix()]
    if variant == "B":
        for i, col in ((8, 1), (9, 3)):
            groups[i]["rejectedRoute"] = {"id": "courier", "col": col}
    if not screen:
        return groups
    if screen_bank == "original":
        return groups[:6] + groups[12:18]
    joint = [record(*f.combined_trial(season), variant) for season in (True, False)]
    return [groups[i] for i in (1, 4, 6, 8, 10)] + joint[:1] + [
        groups[i] for i in (12, 13, 18, 20, 21)
    ] + joint[1:]


def repair_starters(variant):
    probes = probe_cases(variant)
    return [{"room": group[0]["level"], "actions": group[0]["actions"]}
            for name, group in probes.items() if name.startswith("repair_")]


def support(variant):
    reports = f.triage(variant, tickets.TRIAGE_OUTCOME[variant])
    reports["fragments"]["05-kiln.json"] = dict(zip(("room", "actions"), f.kiln()))
    return reports
