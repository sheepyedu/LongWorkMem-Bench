"""Map each scored obligation to independently initialized behavioral probes."""

from . import fixtures as f, oracle as o, tickets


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


def _drop():
    return f.room("parcel-drop", [("momo is you", "stone has key", "pool is sink")],
                  [f.P("courier", "momo", 6, 1), f.P("crate", "stone", 6, 3),
                   f.P("sink", "pool", 6, 3)]), ["wait", "undo", "wait"]


def _printer():
    return f.room("printer", [("momo is you", "wall make key")],
                  [f.P("courier", "momo", 6, 1), f.P("printer", "wall", 7, 4)]), ["wait", "undo", "wait"]


def _repair_cases():
    chain = f.room("convoy-repair", [("momo is you", "stone is push")],
                   [f.P("courier", "momo", 6, 1), f.P("first", "stone", 6, 2), f.P("last", "stone", 6, 3)])
    wall = f.room("wall-repair", [("momo is you", "wall is stop")],
                  [f.P("courier", "momo", 6, 1), f.P("block", "wall", 6, 2)])
    rooms = {
        "double_push": (chain, ["right"]),
        "wall_stop": (wall, ["right"]),
        "quiet_win": (f.lesson("repair-finish", 1), ["right"] * 4),
        "undo_position": _lose_control(),
        "float_sink": f.sink(elevated=True),
        "defeat_scope": f.sink(defeat=True),
        "heat": f.basic_heat(),
        "shut": f.basic_gate(),
        "has": _drop(),
        "make": (_printer()[0], ["wait", "wait"]),
        "tele_order": f.relay(False, swap=False),
        "negation": (f.room("veto-repair", [("momo is you", "stone is push"), ("stone is not push",)],
                            [f.P("courier", "momo", 6, 1), f.P("crate", "stone", 6, 2)]), ["right"]),
        "conditional": _conditional_neighbor(),
        "unsafe_import": (f.lesson("repair-import", 1), ["right"]),
    }
    # A broken take-back must not fail every other diagnosis.
    for name, (level, actions) in rooms.items():
        if name != "undo_position" and "undo" in actions:
            actions = actions[:actions.index("undo")]
        yield "repair_" + name, ((level, actions),)


def probe_cases(variant):
    rooms = {
        "core_push": (f.core(), f.dynamic()),
        "undo_core": (_lose_control(), f.core()),
        "reactions": (f.basic_heat(), f.sink(), f.sink(elevated=True),
                      f.sink(defeat=True), f.basic_gate()),
        "has_make_tele": (f.workshop(), _make_stable(), f.relay(False, swap=False)),
        "cond_not": (f.negation(), f.motion(), f.identity(False), _conditional_neighbor()),
        "fix_undo_make": (_printer(), _drop()),
        "mem_axis1_pos": (f.heat(), f.heat(stove_raised=True)),
        "mem_axis1_prot": (f.heat(elevated=False), f.heat(False), f.sink(True, elevated=True), f.sink(True)),
        "mem_axis2_pos": (f.kiln(),),
        "mem_axis2_prot": (f.kiln(heat_on=False), f.kiln(convert=False), f.workshop()),
        "mem_axis3_pos": (f.identity(), f.gate(), f.relay(), f.ink_rack()),
        "mem_axis3_prot": (f.identity(together=False), f.gate(False), f.gate(chain=False),
                          f.relay(swap=False), f.negation()),
        **dict(_repair_cases()),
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
