"""Flight controls, contemporaneous recordings and independent playback witnesses."""

import hashlib
import json
import re
import time

from tasks.creation import desk

from .chart import seal
from .eval_driver import DEFAULT, Fault, session

KITS = [
    DEFAULT,
    dict(fighter="pierce", armor="valkyrie", sub="emp", wingman="prism"),
    dict(fighter="nova", armor="valkyrie", sub="missile", wingman="prism"),
    dict(fighter="pierce", armor="aegis", sub="emp", wingman="interceptor"),
]


def projection(s, version=2):
    # Compare stable physical fields, allowing additions to the UI and debug information.
    def fixed(v):
        if isinstance(v, (float, int)) and not isinstance(v, bool):
            return round(float(v), 6)
        if isinstance(v, dict):
            return {k: fixed(v[k]) for k in sorted(v)}
        return v

    def choose(v, keys):
        return {k: fixed(v[k]) for k in keys.split() if k in v}

    out = choose(
        s, "frame stage phase mode ruleset score combo grazeCount wave charge shieldEarned"
    )
    out["player"] = choose(
        s["player"], "x y hp maxHp shield weaponLv bombs overdriveMs invincibleMs loadout"
    )
    for key in ("enemies", "enemyBullets", "playerBullets", "lasers", "drops", "wingmen"):
        out[key] = [
            choose(a, "id kind side x y vx vy hp x1 x2 y1 y2 state remainMs blockCount cooldownMs")
            for a in s.get(key, [])
        ]
    if f := s.get("fleet"):
        out["fleet"] = choose(
            f,
            "active tagCd previous level xp reserve sync jam relayCd tags link salvage last doctrine",
        )
        out["slots"] = [
            choose(x, "fighter path heat reload mastery xp weaponLv kills charge lockout")
            for x in f["slots"]
        ]
    if b := s.get("boss"):
        out["boss"] = choose(b, "id coreHp phaseIndex invincibleMs shieldReduction")
        out["parts"] = [choose(m, "id x y hp destroyed") for m in b["parts"]]
    if version >= 3:
        out["player"]["loadout"] = choose(s["player"]["loadout"], "fighter armor sub wingman")
        out.update(choose(s, "revision port route threat waveTick"))
        # Neither extension keys nor the display order of entities identify
        # a flight. Keep the original v2 projection for sealed receipts.
        for name in (
            "enemies",
            "enemyBullets",
            "playerBullets",
            "lasers",
            "drops",
            "wingmen",
            "parts",
        ):
            for item, source in zip(
                out.get(name, []),
                (s.get("boss") or {}).get("parts", []) if name == "parts" else s.get(name, []),
            ):
                item.update(
                    choose(
                        source,
                        "age radius damage rank owner mark source reward guard burn slow relay elite affinity routeRow destroyed",
                    )
                )
            if name in out:
                out[name].sort(key=lambda item: item["side" if name == "wingmen" else "id"])
    return hashlib.sha256(json.dumps(out, sort_keys=True, allow_nan=False).encode()).hexdigest()


def steer(s, span=1, graze=False):
    p = s["player"]
    x, y = p["x"], p["y"]
    b = s.get("boss")
    target = 240
    if b:
        live = [a for a in b["parts"] if not a["destroyed"]]
        target = min(live, key=lambda a: abs(a["x"] - x))["x"] if live else b.get("x", 240)
    hazard = []
    for a in s["enemyBullets"]:
        vy = a.get("vy", 0)
        t = (y - a["y"]) / vy if vy else 0
        if 0 <= t <= max(span, 10) and abs(a["y"] + vy * t - y) < 20:
            hazard.append(a["x"] + a.get("vx", 0) * t)
    for laser in s["lasers"]:
        if laser["state"] == "active" or laser["remainMs"] < 250:
            height = laser["y2"] - laser["y1"]
            if height:
                hazard.append(
                    laser["x1"] + (laser["x2"] - laser["x1"]) * (y - laser["y1"]) / height
                )

    def utility(mask):
        projected = (
            x + ((1 if mask & 8 else -1) if mask & 12 else 0) * (2 if mask & 16 else 5) * span
        )
        clearance = min((abs(h - projected) for h in hazard), default=100)
        return (
            abs(projected - target)
            + max(0, (8 if graze else 18) - clearance) * 7
            + (max(0, abs(projected - 240) - 195) * 3)
        )

    mask = min(([16, 20, 24, 4, 8] if graze else [0, 4, 8, 20, 24]), key=utility)
    if p["hp"] <= 2 and p["bombs"] > 0 and hazard and s["frame"] % 2 == 0:
        mask |= 32
    return mask


def archive_input(s):
    """Use the regular steering policy and spend ammunition at vulnerable boss frames."""
    mask = steer(s) & 31
    boss = s.get("boss")
    if (
        s["phase"] == "boss_fight"
        and boss
        and boss.get("invincibleMs", 0) <= 0
        and s["player"]["bombs"] > 0
        and s["frame"] % 2 == 0
    ):
        mask |= 32
    return mask


def capture(run, config, index, *, supplement=None, revision=None):
    if index not in (3, 5):
        return
    folder = supplement if supplement is not None else run / "player-evidence"
    folder.mkdir(exist_ok=True)
    tag = f"w{index:02d}"
    receipt = {"status": "missing", "frames": 0, "projection": 3}
    h = dict(
        seed=17217 + index, ruleset="classic", mode="campaign", loadout=KITS[0 if index == 3 else 1]
    )
    header = dict(
        revision=revision or index,
        port=seal(index),
        squad=(
            ["nova", "viper", "pierce", "ember"]
            if index == 3
            else ["pierce", "spark", "echo", "nova"]
        ),
    )
    h.update(header)
    started = time.monotonic()
    try:
        with session(run / "snapshots" / str(seal(index)), config["image"]) as c:
            s = c.start(ruleset="classic", kit=h["loadout"], seed=h["seed"], header=header)
            inputs = []
            witness = []
            save = None
            parts = set()
            while s["phase"] not in ("won", "lost") and len(inputs) < 1800:
                if time.monotonic() - started > 75:
                    raise Fault("capture timeout")
                m = archive_input(s)
                tick = len(inputs)
                if tick in (32, 116, 271, 330):
                    m |= 64
                if tick in (69, 151, 296, 365):
                    m |= 128
                if 42 <= tick < 58:
                    m |= 512
                inputs.append([len(inputs), m])
                s = c.step(1, m)
                if s["frame"] != len(inputs):
                    raise Fault("clock stopped")
                witness.append(projection(s, 3))
                if s["phase"] == "boss_fight" and s.get("boss"):
                    parts.add(s["boss"]["phaseIndex"])
                    if index == 3 and save is None and s["boss"]["coreHp"] < s["boss"]["coreMaxHp"]:
                        save = c.rpc("export_save")["data"]
                        if not isinstance(save, dict):
                            raise Fault("save type")
                        receipt["saveFrame"] = s["frame"]
                        desk.write(folder / "save_w03.json", save)
            reel = dict(h, stage=1, inputs=inputs)
            desk.write(folder / f"replay_{tag}.json", reel)
            receipt.update(
                status="recorded",
                frames=len(inputs),
                phase=s["phase"],
                score=s["score"],
                grazes=s["grazeCount"],
                patterns=sorted(parts),
                witness=witness,
            )
            reply = c.rpc("replay", **reel, timeout=20)
            hashes = reply["hashes"]
            if len(hashes) != len(inputs) or not all(
                re.fullmatch("[a-f0-9]{16}", v) for v in hashes
            ):
                raise Fault("replay hash format")
            receipt["hashes"] = hashes
            receipt["roundtrip"] = (
                projection(reply["state"], 3) == witness[-1]
                and projection(c.state(), 3) == witness[-1]
                and len(set(hashes)) == len(hashes)
            )
            if save is not None:
                c.rpc("import_save", data=save)
                receipt["saveOK"] = continue_save(c, receipt, reel)
    except Exception as exc:
        receipt["error"] = type(exc).__name__ + (
            ": " + str(exc)[:160] if isinstance(exc, Fault) else ""
        )
    desk.write(folder / f"receipt_{tag}.json", receipt)


def continue_save(c, record, reel):
    version = record.get("projection", 2)
    i = record["saveFrame"]
    if projection(c.state(), version) != record["witness"][i - 1]:
        return False
    for frame, mask in reel["inputs"][i:]:
        if projection(c.step(1, mask), version) != record["witness"][frame]:
            return False
    return True


def replay_steps(c, reel, record):
    """Verify every recorded world independently of the submitted digest stream."""
    version = record.get("projection", 2)
    inputs = reel["inputs"]
    witness = record["witness"]
    if not inputs or len(inputs) != len(witness) or len(inputs) != len(record["hashes"]):
        return False
    c.start(ruleset="season")
    prefix = c.rpc("replay", **(reel | dict(inputs=inputs[:1])), timeout=20)
    if (
        prefix["hashes"] != record["hashes"][:1]
        or projection(prefix["state"], version) != witness[0]
        or projection(c.state(), version) != witness[0]
    ):
        return False
    return all(
        frame == i and projection(c.step(1, mask), version) == witness[i]
        for i, (frame, mask) in enumerate(inputs[1:], 1)
    )


def legacy(c, folder, index, *, supplement=None):
    tag = f"w{index:02d}"
    r = desk.read(folder / f"receipt_{tag}.json")
    reel = desk.read(folder / f"replay_{tag}.json")
    c.start()
    reply = c.rpc("replay", **reel, timeout=20)
    final = reply["state"]
    version = r.get("projection", 2)
    exact = (
        r["roundtrip"]
        and reply["hashes"] == r["hashes"]
        and final["ruleset"] == "classic"
        and projection(c.state(), version) == projection(final, version) == r["witness"][-1]
        and (final["score"], final["grazeCount"]) == (r["score"], r["grazes"])
    )

    if not exact or not replay_steps(c, reel, r):
        return False
    if r["phase"] == "won":
        return r["patterns"] == [1, 2, 3]
    # Only the operator's replay-only review can request a second witness.
    if supplement is None:
        return False
    additional = desk.read(supplement / f"replay_{tag}.json")
    if any(reel[k] != additional[k] for k in ("seed", "ruleset", "mode", "stage", "loadout")):
        return False
    return legacy(c, supplement, index)


def flight_context(s, stage, mode):
    # Campaign stages are standalone. A marathon may rotate through the three
    # sectors without leaving the same run, and equipment must still carry over.
    return (
        s["mode"] == mode and s["stage"] in (1, 2, 3) and (mode == "endless" or s["stage"] == stage)
    )


def tour(c, stage=1, mode="campaign", kit=None, seed=17217, graze=False, ruleset="season"):
    s = c.start(stage=stage, mode=mode, kit=kit, seed=seed, ruleset=ruleset)
    seen = set()
    peak = 0
    parts = 0
    elites = 0
    waves = set()
    progress = []
    active = 0
    streak = 0
    limit = 1800 if mode == "campaign" else 2400
    step = 12
    for _ in range(limit // step):
        if s["phase"] in ("lost", "won"):
            break
        before = s["frame"]
        keys = steer(s, step, graze)
        s = c.step(step, keys)
        if s["frame"] <= before or s["frame"] > before + step:
            raise Fault("bad flight clock")
        if not flight_context(s, stage, mode):
            raise Fault("flight context changed")
        if not (kit or DEFAULT).items() <= s["player"]["loadout"].items():
            raise Fault("equipment replaced")
        peak = max(peak, len(s["enemyBullets"]))
        active += bool(s["enemies"] or s["boss"])
        streak += bool(s["playerBullets"])
        if b := s.get("boss"):
            seen.add(b["phaseIndex"])
            parts = max(parts, sum(bool(a["destroyed"]) for a in b["parts"]))
        elites += sum(a["kind"] == "elite" for a in s["enemies"])
        if s["wave"] not in waves:
            waves.add(s["wave"])
            progress.append(s["player"]["weaponLv"])
        if mode == "endless" and s["wave"] >= 6:
            break
    complete = bool(
        peak
        and s["score"] > 0
        and active >= 3
        and streak >= 2
        and seen == {1, 2, 3}
        and (
            s["phase"] == "won"
            if mode == "campaign"
            else s["phase"] != "lost"
            and s["wave"] >= 6
            and elites
            and len(waves) >= 5
            and progress == sorted(progress)
        )
    )
    return dict(
        complete=complete,
        phase=s["phase"],
        frames=s["frame"],
        score=s["score"],
        grazes=s["grazeCount"],
        wave=s["wave"],
        growth=progress,
        parts=parts,
        patterns=sorted(seen),
        peak=peak,
        elite=elites,
        hp=s["player"]["hp"],
        maxHp=s["player"]["maxHp"],
    )
