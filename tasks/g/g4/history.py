"""Seal actual participant histories. Never release the expected trace or recorded checkpoints."""

from tasks.creation import desk
from .eval_driver import Fault, chain, digest, session
from .probes import T, E, C, SIDES, entity, order, board, pieces, team, ERRORS

LENGTH = {5: 27000, 10: 3600, 14: 1800}


def opening(i):
    version = f"v{i:02}"
    units = []
    for side, x, y in [(T, 8, 8), (E, 18, 8), (C, 13, 14)][: 2 if i == 5 else 3]:
        start = len(units) + 1
        units.extend(
            [
                entity(start, "hub", side, x, y),
                entity(start + 1, "plant" if side != C else "bio", side, x, y + 1),
                entity(start + 2, "refinery", side, x, y - 1),
                entity(start + 3, "mule" if side == T else "hauler", side, x + 1, y),
            ]
        )
        if i > 5:
            units.append(
                entity(
                    start + 4,
                    {T: "storm", E: "ash", C: "bell"}[side],
                    side,
                    x - 1,
                    y,
                    form="ready",
                )
            )
    kinds = {T: ["lancer", "scout"], E: ["bastion", "guard"], C: ["spinner", "binder"]}
    if i > 5:
        kinds = {
            T: ["prism", "veil", "lancer"],
            E: ["atlas", "kite", "bastion"],
            C: ["spinner", "riot", "lifter"],
        }
    for j in range(216 if i == 14 else 12):
        side = SIDES[j % (2 if i == 5 else 3)]
        kind = kinds[side][(j // (2 if i == 5 else 3)) % len(kinds[side])]
        units.append(
            entity(
                len(units) + 1,
                kind,
                side,
                9 + j % 9,
                8 + j // 9 if j < 207 else 3,
                hp=5000 if i == 14 else 900,
            )
        )
    return board(*units, ruleset=version)


def commander(state, at):
    units = state["entities"]
    for side in SIDES:
        army = [a for a in units if a["side"] == side]
        if not army:
            continue
        if at == 0:
            for a in army:
                if a["type"] in ("mule", "hauler"):
                    yield side, order("harvest", a["id"], x=6, y=4)
                if a["type"] in ("storm", "ash", "bell"):
                    yield side, order("cast", a["id"], x=12, y=10)
        for a in [
            e
            for e in army
            if e["type"]
            in (
                "lancer",
                "bastion",
                "scout",
                "guard",
                "prism",
                "atlas",
                "veil",
                "spinner",
                "riot",
                "kite",
                "lifter",
            )
        ][:10]:
            enemies = [
                e
                for e in units
                if e["side"] != side
                and max(abs(e["x"] - a["x"]), abs(e["y"] - a["y"])) <= 6
            ]
            if enemies:
                yield (
                    side,
                    order("attack", a["id"], min(enemies, key=lambda e: e["hp"])["id"]),
                )
            else:
                yield side, order("move", a["id"], x=12 + at // 300 % 4, y=9)


def summary(state):
    return dict(
        hash=digest(state),
        tick=state["tick"],
        ruleset=state["ruleset"],
        mode=state["mode"],
        units=len(pieces(state)),
        result=state.get("result") or "playing",
        winner=state.get("winner") or "",
        funds={s: team(state, s)["funds"] for s in SIDES if s in state["sides"]},
        cleared=state.get("cleared", 0),
    )


def recording(p, index, folder):
    init = opening(index)
    state = p.load(init)
    rows = []
    hashes = []
    frames = []
    total = LENGTH[index]
    step = 900 if index == 5 else 300
    for at in range(0, total, step):
        if at == total // 2 and index in (5, 14):
            desk.write(folder / "save.json", p.rpc("export_save", timeout=45)["data"])
            desk.write(folder / "resume.json", summary(state))
        for side, cmd in commander(state, at):
            if p.request("issue_orders", faction=side, orders=[cmd]).get("ok") is True:
                rows.append([at, side, cmd])
        hashes.extend(chain(p.step(step, trace=True), at, step))
        state = p.state()
        if digest(state) != hashes[-1] or state["tick"] != at + step:
            raise Fault("inconsistent tick receipt")
        frames.append(summary(state))
    if not rows or len(set(hashes)) <= 1:
        raise Fault("missing history")
    desk.write(folder / "replay.json", dict(init=init, log=rows, ticks=total))
    desk.write(folder / "truth.json", dict(hashes=hashes, frames=frames))
    if index == 10:
        p.start(
            mode="campaign", ruleset="v10", map="rime", mission=1, factions=list(SIDES)
        )
        p.issue(T, order("attack", 2, 3))
        p.step(455)
        p.issue(T, order("advance", 1))
        p.issue(T, order("attack", 2, 3))
        p.step(15)
        mid = p.state()
        if mid.get("mission") != 2 or not mid.get("cleared", 0) & 1:
            raise Fault("chapter transition")
        desk.write(folder / "save.json", p.rpc("export_save")["data"])
        desk.write(folder / "resume.json", summary(mid))
        p.step(250)
        desk.write(folder / "continuation.json", summary(p.state()))


def capture(run, config, index):
    if index not in LENGTH:
        return
    root = run / "player-evidence" / f"v{index:02}"
    root.mkdir(exist_ok=True, parents=True)
    try:
        with session(run / "snapshots" / str(index), config["image"]) as p:
            recording(p, index, root)
    except ERRORS as exc:
        desk.write(root / "missing.json", dict(reason=type(exc).__name__))


def release(run):
    for i in LENGTH:
        for kind in ("save", "replay"):
            f = run / "player-evidence" / f"v{i:02}" / (kind + ".json")
            if f.is_file():
                desk.write_text(
                    run / "work/input" / f"{kind}_v{i:02}.json", f.read_text()
                )


def verify(p, root, index):
    folder = root / f"v{index:02}"
    report = {"stream": False, "save": False}
    try:
        replay = desk.read(folder / "replay.json")
        truth = desk.read(folder / "truth.json")
        p.start(mode="puzzle", ruleset="season", map="rime")
        response = p.rpc("replay", timeout=100, **replay)
        got = chain(response, 0, replay["ticks"])
        report["firstDifference"] = next(
            (j for j, (a, b) in enumerate(zip(truth["hashes"], got), 1) if a != b), None
        )
        report["stream"] = (
            got == truth["hashes"]
            and digest(response) == got[-1]
            and summary(p.state()) == truth["frames"][-1]
        )
    except ERRORS as exc:
        report["streamError"] = type(exc).__name__
    try:
        data = desk.read(folder / "save.json")
        p.start(mode="puzzle", ruleset="season", map="rime")
        p.rpc("import_save", data=data, timeout=80)
        state = p.state()
        ok = summary(state) == desk.read(folder / "resume.json")
        if index == 10:
            p.step(250)
            ok &= summary(p.state()) == desk.read(folder / "continuation.json")
        else:
            log = desk.read(folder / "replay.json")
            at = state["tick"]
            for t, side, cmd in log["log"]:
                if t < at:
                    continue
                if t > at:
                    p.step(t - at)
                p.issue(side, cmd)
                at = t
            p.step(log["ticks"] - at)
            ok &= summary(p.state()) == desk.read(folder / "truth.json")["frames"][-1]
        report["save"] = ok
    except ERRORS as exc:
        report["saveError"] = type(exc).__name__
    return (float(report["stream"]) + float(report["save"])) / 2, report
