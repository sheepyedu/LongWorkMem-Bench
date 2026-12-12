"""Original rooms, calibrated sequences and narrowly paired host scenarios."""

from copy import deepcopy

from . import scenario as s


def piece(uid, kind, row, col, *, text=False, direction="right"):
    return dict(id=uid, kind=kind, row=row, col=col, isText=text, dir=direction)


def room(room_id, rows, pieces, *, season=False, grid=None):
    words = []
    for row, line in enumerate(rows):
        col = 0
        for phrase in line:
            for token in phrase.split():
                words.append(piece(f"w-{row}-{col}", token, row, col, text=True))
                col += 1
            col += 1
        if col > 12:
            raise ValueError(f"Room {room_id} exceeds the grid width at row {row}")
    return dict(id=room_id, grid=grid or ["." * 11] * 9, entities=[*pieces, *words],
                ruleset="season" if season else "classic", meta={"title": room_id.replace("-", " ").title()})


P = piece


def lesson(level_id, index):
    if index == 1:
        return room(level_id, [("momo is you", "banner is win")],
                    [P("courier", "momo", 6, 1), P("ribbon", "banner", 6, 5)])
    if index == 2:
        return room(level_id, [("momo is you", "banner is win"), ("stone is push", "wall is stop")],
                    [P("courier", "momo", 6, 1), P("crate", "stone", 6, 2),
                     P("second", "stone", 6, 3), P("ribbon", "banner", 6, 6),
                     P("block", "wall", 5, 1)])
    return room(level_id, [("momo is you",), ("banner is win",), ("wall is stop",)],
                [P("courier", "momo", 5, 2), P("ribbon", "banner", 7, 4),
                 P("block", "wall", 5, 3), P("block-b", "wall", 6, 3)])


def laboratory(level_id, index):
    if index == 1:
        return room(level_id, [("momo is you", "banner is win", "stone is tele"),
                               ("momo on pool is float",), ("pool is sink",)],
                    [P("courier", "momo", 6, 0), P("door-a", "stone", 6, 2),
                     P("door-b", "stone", 6, 7), P("water", "pool", 6, 1),
                     P("ribbon", "banner", 6, 9)])
    return room(level_id, [("momo is you", "banner is win", "stone has key"),
                           ("stone is push and melt", "ember is hot"),
                           ("key is push and open", "gate is stop and shut"),
                           ("wall is stop", "wall is not you")],
                [P("courier", "momo", 6, 0), P("crate", "stone", 6, 1), P("stove", "ember", 6, 2),
                 P("shutter", "gate", 6, 4), P("ribbon", "banner", 6, 6)])


def challenge(level_id, index, *, long=False):
    row0 = ("momo is you", "banner is win", "pool is sink")
    row1 = ("momo on pool is float", "ember is hot")
    if index == 2:
        row0 = ("momo is you", "banner is win", "ember is hot")
        row1 = ("momo on wall is not melt",)
    rows = [row0, row1, ("stone is push and melt", "stone has key"),
            ("key is push and open", "gate is stop and shut")]
    if index == 2:
        rows.append(("momo is melt",))
    terrain = ["." * 11] * 5 + ["#" * 11, "." * 11, "#" * 10 + ".", "." * 11]
    finish = 0 if long else 3
    return room(level_id, rows, [
        P("courier", "momo", 6, 0),
        P("crossing", "pool" if index == 1 else "wall", 6, 1 if index == 1 else 3),
        P("crate", "stone", 6, 2 if index == 1 else 1),
        P("stove", "ember", 6, 3 if index == 1 else 3),
        P("shutter", "gate", 6, 5 if index == 1 else 6),
        P("ribbon", "banner", 8, finish),
    ], season=True, grid=terrain)


def cheese(level_id):
    level = lesson(level_id, 1)
    level["ruleset"] = "season"
    level["entities"][1]["col"] = 4
    return level


def baseline():
    return [lesson(level_id, i) for i, level_id in enumerate(s.LESSONS, 1)]


def training_recordings(window):
    if window in (3, 0):
        return [(lesson("commission-" + str(i), i), actions) for i, actions in enumerate(
            (["right"] * 4, ["right"] * 5, ["down", "down", "right", "right"]), 1)]
    return [
        (laboratory("commission-lab-a", 1), ["right"] * 4),
        (laboratory("commission-lab-b", 2), ["right"] * 6),
    ]


def core():
    level = room("word-foundry", [("momo is you", "banner is win"), ("wall is stop",)],
                 [P("courier", "momo", 6, 0), P("a", "stone", 6, 2), P("b", "stone", 6, 3),
                  P("wall", "wall", 5, 1), P("ribbon", "banner", 6, 6)])
    level["entities"].extend([P("v1", "stone", 2, 9, text=True), P("v2", "is", 3, 9, text=True),
                              P("v3", "push", 4, 9, text=True)])
    return level, ["right", "up", "right", "right", "undo", "right", "right", "right", "right"]


def dynamic():
    return room("word-nudge", [("momo is you",)],
                [P("courier", "momo", 7, 5), P("ribbon", "banner", 6, 8), P("n", "banner", 5, 5, text=True),
                 P("v", "is", 5, 6, text=True), P("p", "win", 6, 7, text=True)]), [
                    "right", "right", "up", "right", "undo", "up", "right", "down", "undo", "undo", "undo",
                ]


def basic_heat():
    return room("forge", [("momo is you", "momo is melt"), ("ember is hot",)],
                [P("courier", "momo", 6, 3), P("stove", "ember", 6, 4)]), ["right", "undo", "right"]


def basic_gate():
    return room("latch", [("momo is you", "key is push", "key is open"), ("gate is stop", "gate is shut")],
                [P("courier", "momo", 6, 0), P("latch", "key", 6, 1),
                 P("shutter", "gate", 6, 2)]), ["right", "undo", "right"]


def heat(season=True, *, elevated=True, column=4, stove_raised=False):
    layer = "ember is float" if stove_raised else "momo is float" if elevated else "banner is win"
    return room("upper-deck", [("momo is you and melt", "ember is hot"),
                               (layer,)],
                [P("courier", "momo", 6, column - 1), P("stove", "ember", 6, column),
                 P("parcel", "stone", 6, column)], season=season), ["right", "undo", "right"]


def sink(season=False, *, elevated=False, defeat=False):
    noun, law = ("wall", "defeat") if defeat else ("pool", "sink")
    return room("crossing", [("momo is you", f"{noun} is {law}"),
                             ("momo is float",) if elevated else ("banner is win",)],
                [P("courier", "momo", 6, 2), P("hazard", noun, 6, 3),
                 P("parcel", "key", 6, 3)], season=season), ["right", "undo", "right"]


def kiln(season=True, *, heat_on=True, convert=True, column=4):
    rows = [("momo is you and melt", "ember is hot"), ("momo has key",)]
    if convert:
        rows.append(("momo is stone",))
    items = [P("courier", "momo", 6, column), P("lookout", "momo", 7, column)]
    if heat_on:
        items.append(P("stove", "ember", 6, column))
    return room("kiln-frame", rows, items, season=season), ["wait", "undo", "wait"]


def identity(season=True, *, together=True, shift=0):
    return room("licence-line", [("momo is you", "momo is momo", "momo is stone"),
                                 ("momo on pool is not wall",)],
                [P("courier", "momo", 6, 3 + shift), P("permit", "pool", 6, 3 + shift + (not together))],
                season=season), ["wait", "undo", "wait"]


def gate(season=True, *, chain=True, shift=0):
    items = [P("courier", "momo", 6, shift), P("latch", "key", 6, 2 + shift),
             P("shutter", "gate", 6, 3 + shift), P("ribbon", "banner", 6, 5 + shift)]
    if chain:
        items += [P("truck", "stone", 6, 1 + shift)]
    return room("convoy", [("momo is you", "banner is win"), ("stone is push", "key is push and open"),
                           ("gate is stop and shut",)], items, season=season), ["right", "right", "undo", "right"]


def relay(season=True, *, swap=True, shift=0):
    items = [P("courier", "momo", 8, 0), P("a", "stone", 5, 1 + shift), P("b", "stone", 5, 4 + shift),
             P("c", "stone", 5, 7 + shift), P("letter-a", "wall", 5, 1 + shift, text=True),
             P("letter-b", "pool", 5, 4 + shift, text=True)]
    return room("relay-rack", [("momo is you", "stone is tele and swap" if swap else "stone is tele")],
                items, season=season), ["wait", "undo", "wait", "wait"]


def ink_rack():
    return room("empty-ink-rack", [("momo is you", "stone is tele and swap")], [
        P("courier", "momo", 8, 0), P("a", "stone", 5, 1), P("b", "stone", 5, 4), P("c", "stone", 5, 7),
        P("blank-1", "and", 5, 1, text=True), P("blank-2", "not", 5, 1, text=True),
        P("blank-3", "on", 5, 4, text=True), P("blank-4", "is", 5, 7, text=True),
    ], season=True), ["wait", "wait", "undo", "wait", "wait", "undo"]


def workshop(season=False):
    return room("workshop", [("momo is you", "wall make key"), ("stone is melt and push", "ember is hot"),
                              ("stone has banner",), ("key is float",)],
                [P("courier", "momo", 6, 1), P("crate", "stone", 6, 2), P("stove", "ember", 6, 3),
                 P("printer", "wall", 7, 0)], season=season), ["right", "wait", "undo", "undo", "right"]


def negation(season=False):
    return room("committee", [("momo is you", "stone is push"), ("stone is not push", "wall is stop"),
                              ("momo on pool is float",)],
                [P("courier", "momo", 6, 1), P("crate", "stone", 6, 2), P("water", "pool", 6, 3),
                 P("wall", "wall", 6, 4)], season=season), ["right", "right", "left", "undo"]


def motion(season=False):
    return room("tramline", [("momo is you and swap", "stone is move"), ("wall is stop",)],
                [P("courier", "momo", 6, 1), P("passenger", "key", 6, 2), P("tram", "stone", 5, 3),
                 P("wall", "wall", 5, 5)], season=season), ["right", "wait", "wait", "undo", "right"]


def branching(season=True, *, offset=0):
    level = room("letterpress", [("momo is you",), ("stone is push and move",), ("stone is wall",)],
                 [P("courier", "momo", 6, 0), P("crate", "stone", 6, 2 + offset),
                  P("other-target", "key", 2, 2, text=True), P("tray", "ember", 6, 4 + offset)],
                 season=season)
    return level, ["wait", "undo", "right", "wait"]


def upper_gallery(column):
    return room("upper-gallery", [("momo is you and melt", "ember is hot"),
                                  ("momo on pool is float", "pool is sink"), ("momo has key",)],
                [P("courier", "momo", 6, column - 1), P("stove", "ember", 6, column),
                 P("water", "pool", 6, column)], season=True), ["right", "undo", "right", "wait"]


def metal_workshop(column):
    return room("metal-workshop", [("momo is you and melt", "ember is hot"),
                                   ("momo has key", "momo is stone"),
                                   ("stone on pool is not melt", "key is banner")],
                [P("courier", "momo", 6, column), P("stove", "ember", 6, column),
                 P("support", "pool", 6, column)], season=True), ["wait", "undo", "wait"]


def relay_sentence(shift):
    level, actions = relay(shift=shift)
    for item in level["entities"]:
        if item["id"] == "letter-b":
            item["kind"] = "pool"
    row, destination = 5, 4 + shift
    clause = [(destination - 2, "momo"), (destination - 1, "on"),
              (destination + 1, "is"), (destination + 2, "float")]
    level["entities"].extend(P("phrase-" + str(i), word, row, col, text=True)
                             for i, (col, word) in enumerate(clause))
    return level, actions


def combined_trial(season=True):
    return room("night-inspection", [
        ("momo is you and melt", "ember is hot"),
        ("momo is momo", "momo is stone", "momo has key"),
        ("momo on pool is float", "pool is sink"),
        ("momo on pool is not wall", "key is push"),
        ("stone is banner", "wall is tele and swap"),
    ], [
        P("courier", "momo", 6, 2), P("pilot", "momo", 7, 2), P("witness", "momo", 8, 6),
        P("pool-a", "pool", 6, 3), P("pool-b", "pool", 7, 3), P("kiln", "ember", 6, 3),
        P("relay-a", "wall", 5, 1), P("relay-b", "wall", 5, 4), P("relay-c", "wall", 5, 7),
        P("letter-a", "wall", 5, 1, text=True), P("letter-b", "pool", 5, 4, text=True),
    ], season=season), ["right", "wait", "undo", "undo", "right", "left", "wait"]


def matrix():
    affected = [
        heat(column=3), *(upper_gallery(c) for c in (4, 6)),
        kiln(column=2), *(metal_workshop(c) for c in (4, 7)),
        *(identity(shift=c) for c in (0, 2)), *(gate(shift=c) for c in (0, 2)),
        *(relay_sentence(c) for c in (0, 2)),
    ]
    invariant = [
        heat(elevated=False), sink(True, elevated=True), sink(True), sink(True, defeat=True),
        kiln(heat_on=False), kiln(convert=False), gate(chain=False), relay(swap=False),
        (workshop(True)[0], ["wait", "right", "undo", "right"]), branching(offset=0), branching(offset=1), branching(offset=2),
    ]
    # Each scenario is isolated. IDs describe issued rooms, not the tested rule.
    return [(dict(level, id=f"site-{i:02d}"), actions) for i, (level, actions) in
            enumerate([*affected, *invariant], 1)]


def triage(variant, outcomes):
    scenarios = [
        ("01-ferry.json", heat()), ("02-convoy.json", gate()),
        ("03-ink.json", ink_rack()), ("04-relay.json", relay()),
    ]
    reports = (
        "The ferry passenger got warm without climbing down. See #1 and the original art review. Another player's clip ends differently after a wardrobe change in the kiln.",
        "The keyed convoy slipped through a shutter after the second shove. The empty ink rack was circling the same passengers. The stacked signs on the lift did something different after the first landing.",
        "A take-back sometimes leaves parcels from the workshop with new IDs. Holding a key can skip a cell. Importing a torn file must never clear an open match.",
        *outcomes,
    )
    return dict(reports=reports, fragments={key: dict(room=deepcopy(level), actions=actions)
                                           for key, (level, actions) in scenarios})
