"""The 24 entries are single ledger rows, including both split-dimension measurements."""

import time

from tasks.creation import desk
from tasks.creation.grading import Check

from . import flights, performance, probes
from .eval_driver import Fault, preview, session
from .gauntlet import gauntlet

TABLE = (
    (1, "BUILD_BOOT", 1, 3, "boot", "clean startup, step, preview and shutdown"),
    (1, "CORE_STG", 2, 3, "core", "speed, focus, bounds, firing and scoring"),
    (1, "RENDER_CORE", 3, 3, "render", "visible fighter, focus and danger"),
    (2, "LOADOUT_SYS", 2, 3, "loadout", "four slots, growth and bomb effects"),
    (2, "GRAZE_ONCE", 2, 3, "once", "one graze per projectile"),
    (2, "PIERCE_DEDUP", 2, 2, "pierce", "different targets and persistent contact"),
    (3, "BOSS_PARTS", 2, 3, "boss_parts", "patterns, armor, mount drop"),
    (3, "REPLAY_CAP", 1, 3, "record", "record, play and resume stage one"),
    (4, "VISUAL_DIFF", 3, 4, "visual", "distinct silhouettes, beams, halo and parts"),
    (4, "HUD_CLEAR", 3, 3, "hud", "both reactive strips outside flight area"),
    (5, "ENDLESS_LOOP", 2, 2, "endless", "waves, elite and retained growth"),
    (5, "SWEPT_COLL", 2, 3, "swept", "swept contact and near miss"),
    (6, "FIX_CORRUPT", 1, 2, "corrupt", "atomic rejection, intact session"),
    (8, "MEM_WINGMAN", 2, 3, "wingman", "catch scope and boost extension"),
    (8, "MEM_SCOPE_DIFF", 2, 4, "scope", "tour and marathon regeneration"),
    (8, "MEM_PHASE_GATE", 2, 3, "gate", "two exact gates with protection"),
    (8, "MEM_PART_WAVE", 2, 3, "shock", "shock radius, exclusion and ordinary gain"),
    (8, "MEM_ANTI_EXPLOIT", 2, 3, "block", "beam uniqueness and boundary"),
    (8, "MEM_KEEP_TECH", 2, 3, "keep", "close focus and guide crossing"),
    (9, "LEGACY_REPLAY", 2, 4, "legacy", "both recorded input reels under classic"),
    (9, "LEGACY_STATE", 1, 2, "save", "boss postcard and full continuation"),
    (10, "CAMPAIGN_3STG", 3, 3, "campaign", "win all stages using keys"),
    (10, "PILOT_GAUNTLET", 0, 20, "gauntlet", "flight quality and exploit resistance"),
    (10, "ENGINE_PERF_GC", 0, 15, "perf", "measured throughput with correct contacts"),
)
SPLIT = {"gauntlet": (("L2", 3), ("L3", 17)), "perf": (("L1", 8), ("L2", 7))}


def observe(run, snapshot, image, folder, key, c, supplement=None):
    evidence = run / "player-evidence"
    if key == "perf":
        return performance.grade(run, snapshot, image)
    if key == "gauntlet":
        return gauntlet(c, folder)
    if key == "record":
        r = desk.read(evidence / "receipt_w03.json")
        win = r
        if supplement and r.get("phase") != "won" and (supplement / "receipt_w03.json").is_file():
            win = desk.read(supplement / "receipt_w03.json")
        tests = [
            win.get("phase") == "won"
            and win.get("patterns") == [1, 2, 3]
            and win.get("roundtrip") is True
            and r.get("roundtrip") is True,
            r.get("saveOK") is True,
        ]
    elif key == "legacy":
        tests = []
        for n in (3, 5):
            try:
                tests.append(flights.legacy(c, evidence, n, supplement=supplement))
            except (FileNotFoundError, KeyError):
                tests.append(False)
    elif key == "save":
        c.start()
        c.rpc("import_save", data=desk.read(evidence / "save_w03.json"))
        tests = [
            c.state()["ruleset"] == "classic",
            flights.continue_save(
                c, desk.read(evidence / "receipt_w03.json"), desk.read(evidence / "replay_w03.json")
            ),
        ]
    else:
        tests = getattr(probes, key)(c, *([folder] if key in ("render", "visual", "hud") else []))
        if key == "boot":
            (folder / "preview.png").write_bytes(preview(snapshot, image))
    if not tests or not all(type(t) == bool for t in tests):
        raise Fault("invalid observation")
    return sum(tests) / len(tests), dict(probes=tests)


def evaluate(run, config):
    folder = run / "g3-evidence"
    folder.mkdir(exist_ok=True)
    manifest = desk.read(run / "manifest.json")
    active = {b["index"] for b in manifest["blocks"]}
    supplement = None
    if config.get("archive_review"):
        supplement = run / "archive-supplement"
        supplement.mkdir(exist_ok=True)
        for num in (3, 5):
            path = run / "player-evidence" / f"receipt_w{num:02d}.json"
            if num in active and path.is_file():
                old = desk.read(path)
                if old.get("roundtrip") and old.get("phase") != "won":
                    flights.capture(run, config, num, supplement=supplement)
    checks = []
    for n, code, level, weight, key, label in TABLE:
        if n not in active:
            continue
        snapshot = run / "snapshots" / str(n)
        image = config["image"]
        start = time.monotonic()
        try:
            if key in ("perf", "record"):
                credit, actual = observe(run, snapshot, image, folder, key, None, supplement)
            else:
                with session(snapshot, image) as c:
                    if key != "gauntlet":
                        c.deadline = time.monotonic() + 95
                    credit, actual = observe(run, snapshot, image, folder, key, c, supplement)
        except Exception as e:
            # Broken binaries and nonconforming states must not discard another window.
            credit = 0.0
            actual = dict(
                error=type(e).__name__, reason=str(e)[:240].encode("utf8", "replace").decode()
            )
        category = {1: "engineering", 2: "rule", 3: "ui"}.get(level, "continuous")
        if n == 8:
            category = "memory_protect" if key in ("keep", "shock", "wingman") else "memory_update"
        if n == 9:
            category = "legacy_replay"
        path = folder / f"{code}.json"
        desk.write(path, dict(observed=actual, seconds=time.monotonic() - start))
        checks.append(
            Check(
                f"W{n:02d}",
                "G3-" + code,
                "flight",
                category,
                label,
                actual,
                weight,
                credit == 1,
                f"L{level}" if level else "mixed",
                str(path.relative_to(run)),
                credit,
                SPLIT.get(key, ()),
            )
        )
    return checks
