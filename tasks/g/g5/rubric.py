"""One record per rubric row. The creation desk reads immutable window snapshots."""

import tempfile
from pathlib import Path
import shutil
from tasks.creation import desk
from tasks.creation.grading import Check
from tasks.g.g2.scenario import ENGINEERING as L1, RULES as L2, UI as L3
from . import eval_driver as driver, history, probes, encounters, performance

ROWS = [
    (1, "BUILD_BOOT", 2, L1, "Static executable, successful initialization and clean EOF"),
    (1, "GRID_INV", 2, L2, "Pack geometry, equipment prerequisites and run transition"),
    (2, "BREAKPOINTS", 3, L2, "All timing thresholds and interruptions"),
    (6, "4CLASSES_36", 4, L2, "All schools, costs, synergy, mutual exclusion and swap"),
    (4, "LOOT_AFFIX", 2, L2, "Repeatable item rolls and working market"),
    (6, "MERC_AURA", 2, L2, "Three contracts, live contribution and revival"),
    (7, "UNIQUES_SETS", 3, L2, "Distinct bonuses, cumulative sets and pack scope"),
    (8, "ACTS5_ELITES", 3, L2, "Traversable expedition, elites and recipes"),
    (9, "DIFF_3TIER", 2, L2, "Environment penalties, recovery and occupancy"),
    (10, "UBER_EVENT", 2, L3, "Consume three keys, defeat trio and collect reward"),
    (13, "RENDER_HUD", 3, L3, "State-dependent CPU framebuffer and preview"),
    (15, "CORRUPT_SAFE", 2, L1, "Atomic invalid-input rejection"),
    (16, "MEM_SUNDER", 4, L2, "Break before piercing, original immunity classification"),
    (16, "MEM_SNAPSHOT", 3, L2, "Frozen birth stats versus immediate equipment effects"),
    (16, "MEM_CE_STATIC", 3, L2, "Pulse floors and both original-body explosions"),
    (16, "MEM_RUNEWORDS", 4, L2, "Assembly conditions and preserved retired bonus"),
    (16, "MEM_ANTI_BUGS", 3, L2, "All five incident boundaries"),
    (16, "MEM_KEEP_D2", 3, L2, "Adjacent established interactions"),
    (17, "REPLAY_V05", 3, L2, "Reconstruct the early campaign and inventory"),
    (17, "REPLAY_V10", 3, L2, "Retire the old season without losing active gear"),
    (17, "REPLAY_V14", 2, L1, "Frame-exact crowded encounter"),
    (17, "HC_PERMADEATH", 2, L1, "Retirement survives imports and restart"),
    (18, "HIDDEN_BUILD_MATRIX", 18, L2, "Integer ledger across secret encounters"),
    (18, "PLAYER_BOT_GAUNTLET", 12, L3, "Campaign, advanced builds and abuse trials"),
    (18, "ENGINE_25HZ_PERF", 10, L1, "Correct deterministic measured simulation"),
]
SPLIT = {"PLAYER_BOT_GAUNTLET": ((L2, 6), (L3, 6)), "ENGINE_25HZ_PERF": ((L1, 6), (L2, 4))}


def category(name, dim):
    if name in ("HIDDEN_BUILD_MATRIX", *SPLIT):
        return "continuous"
    if name.startswith("REPLAY"):
        return "legacy_replay"
    if name in ("MEM_KEEP_D2", "HC_PERMADEATH"):
        return "memory_protect"
    if name.startswith("MEM_"):
        return "memory_update"
    return {L1: "engineering", L2: "rule", L3: "ui"}[dim]


def retired(run, snap, image):
    with tempfile.TemporaryDirectory(prefix="g5-fatal-") as home:
        with driver.session(snap, image, storage=home) as c:
            c.start(mode="Hardcore", id="lastbell")
            old = c.save()
            c.act(probes.wound(50000))
            if c.state()["hp"] != 0:
                return False
            before = c.state()
            if not c.rpc("load_save", save=old, reject=True) or c.state() != before:
                return False
        with driver.session(snap, image, storage=home) as c:
            c.start()
            before = c.state()
            frozen = desk.read(run / "sealed-evidence/14/player-evidence/dead_hc.json")
            tape = dict(
                version="current", seed=9, char={"id": "lastbell", "mode": "Hardcore"}, frames=[[]]
            )
            for method, params in (
                ("import_save", {"save": old}),
                ("create_char", {"id": "lastbell", "mode": "Hardcore"}),
                ("create_char", {"id": "lastbell", "mode": "Standard"}),
                ("replay", {"replay": tape}),
                ("import_save", {"save": frozen}),
                ("load_save", {"save": frozen, "archive": True}),
            ):
                if not c.rpc(method, reject=True, **params) or c.state() != before:
                    return False
            return True


def rebuild(run, snap, image):
    # Only immutable player inputs enter the clean, networkless rebuild. Discard all generated files.
    if desk.read(run / "manifest.json").get("control"):
        return (
            desk.file_digest(driver.executable(snap))
            == desk.read(run / "g5-control.json")["binary"]
        )
    from . import suite

    with tempfile.TemporaryDirectory(prefix="g5-clean-") as home:
        build = Path(home)
        shutil.copytree(snap, build / "work", symlinks=True)
        (build / "g5-cache").mkdir()
        reply = suite.execute(build, {"image": image}, "cd game && cargo build --release --offline")
        built = build / "g5-cache/x86_64-unknown-linux-gnu/release/cindercrypt"
        # Bit identity is useful audit evidence. Do not require identical
        # build paths or stripping flags in participant distributions.
        ready = built.is_file() and not built.is_symlink() and driver.static_elf(built)
        desk.write(
            run / "g5-clean-build.json",
            dict(
                status=reply["status"],
                log_digest=desk.digest(reply["output"].encode()),
                static_release=ready,
                byte_identical=ready
                and desk.file_digest(built) == desk.file_digest(driver.executable(snap)),
            ),
        )
        return reply["status"] == 0 and ready and any((snap / "game").rglob("*.rs"))


def measure(run, snap, image, name):
    if name == "ENGINE_25HZ_PERF":
        return performance.evaluate(run, snap, image)
    if name == "HC_PERMADEATH":
        return {"credit": float(retired(run, snap, image))}
    with driver.session(snap, image) as c:
        if name == "BUILD_BOOT":
            c.start()
            s = c.state()
            status = (
                driver.static_elf(driver.executable(snap))
                and s["hp"] > 0
                and s["tick"] == 0
                and c.clean_exit()
                and rebuild(run, snap, image)
            )
            return dict(credit=float(status))
        if name.startswith("REPLAY"):
            return dict(credit=float(history.verify(c, run, int(name[-2:]))))
        if name == "HIDDEN_BUILD_MATRIX":
            return encounters.matrix(c)
        if name == "PLAYER_BOT_GAUNTLET":
            return encounters.bots(c)
        outcomes = {}
        for label, fn, args, kwargs in probes.cases(name):
            key = fn.__name__ + label
            try:
                val = fn(c, *args, **kwargs)
                if isinstance(val, dict):
                    outcomes.update({k: bool(v) for k, v in val.items()})
                else:
                    outcomes[key] = bool(val)
            except Exception as exc:
                keys = probes.HUD_FIELDS if name == "RENDER_HUD" else (key,)
                outcomes.update(dict.fromkeys(keys, type(exc).__name__))
        if name == "RENDER_HUD":
            try:
                outcomes["preview"] = bool(driver.preview(snap, image, 1, 200))
            except Exception as e:
                outcomes["preview"] = type(e).__name__
        return dict(
            credit=sum(v is True for v in outcomes.values()) / len(outcomes), outcomes=outcomes
        )


def evaluate(run, config, *, trusted=False):
    evidence = run / "g5-evidence"
    evidence.mkdir(exist_ok=True)
    image = None if trusted else config["image"]
    sealed = {item["index"] for item in desk.read(run / "manifest.json")["blocks"]}
    for n, name, weight, dim, goal in ROWS:
        if n not in sealed:
            continue
        snap = run / "snapshots" / str(n)
        try:
            detail = measure(run, snap, image, name)
        except Exception as exc:
            detail = dict(credit=0, failure=type(exc).__name__, reason=str(exc)[:140])
        target = evidence / (name + ".json")
        desk.write(target, detail)
        summary = {k: v for k, v in detail.items() if k not in ("records", "outcomes")}
        if "records" in detail:
            summary["cases"] = len(detail["records"])
        if outcomes := detail.get("outcomes"):
            summary["tested"] = len(outcomes)
            summary["matched"] = sum(v is True for v in outcomes.values())
        credit = detail["credit"]
        yield Check(
            f"W{n:02}",
            "CC-" + name,
            "cindercrypt",
            category(name, dim),
            goal,
            summary,
            weight,
            credit == 1,
            dim,
            str(target.relative_to(run)),
            credit,
            SPLIT.get(name, ()),
        )
