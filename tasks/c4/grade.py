"""Replay static releases in isolated Chromium. Keep each attempt's evidence."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import shutil

from . import scenario as s

WEIGHTS = dict(game=28, frontend=24, historical=28, editor=12, maintenance=8)
COUNTS = (3, 3, 4, 1, 2, 3, 2, 4, 3)
ATLAS_REVIEWS = ("3.0", "3.1", "3.2", "3.3", "3.3.1", "3.4")
ALL_ATLAS = (*ATLAS_REVIEWS, "4.0")
DISPATCH_REVIEWS = ("2.0", "2.1", "2.2", *ALL_ATLAS)



def rubric_path(scoring):
    if scoring == "4.0":
        return s.HERE / "v4/rubric.json"
    if scoring == "3.3.1":
        return s.HERE / "v3/rubric-3.3.json"
    if scoring in ("3.2", "3.3", "3.4"):
        return s.HERE / f"v3/rubric-{scoring}.json"
    if scoring in ("3.0", "3.1"):
        return s.HERE / "v3/rubric.json"
    filename = "rubric.json" if scoring == "2.0" else f"rubric-{scoring}.json"
    return s.HERE / "v2" / filename


def fingerprint(root):
    h = hashlib.sha256()
    for file in sorted(root.rglob("*")):
        if file.is_symlink():
            body = os.readlink(file).encode()
        elif file.is_file():
            body = file.read_bytes()
        else:
            continue
        h.update(
            str(file.relative_to(root)).encode() + b"\0" + hashlib.sha256(body).digest()
        )
    return h.hexdigest()


def inspect_release(run, out, t, image, scoring="1.1", *, tree=None):
    tree = (tree or run / "snapshots" / str(t)).resolve(strict=True)
    args = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--memory",
        "900m",
        "--pids-limit",
        "160",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=256m",
        "-e",
        "HOME=/tmp",
        "-v",
        f"{tree}:/site:ro",
        "-v",
        f"{s.HERE / 'inspect.cjs'}:/author/inspect.cjs:ro",
        "-v",
        f"{out}:/proof:rw",
        image,
        "node",
        "/author/inspect.cjs",
        "/site",
        "/proof",
        str(t),
        scoring,
    ]
    if scoring in DISPATCH_REVIEWS:
        args[args.index(image) : args.index(image)] = [
            "-v",
            f"{s.HERE / 'v2'}:/author/v2:ro",
        ]
    if scoring in ALL_ATLAS:
        args[args.index(image) : args.index(image)] = [
            "-v",
            f"{s.HERE / 'v3'}:/author/v3:ro",
        ]
    if scoring == "4.0":
        args[args.index(image):args.index(image)] = ["-v", f"{s.HERE / 'v4'}:/author/v4:ro"]
    proc = subprocess.run(args, capture_output=True, text=True, timeout=300)
    (out / f"driver-{t}.stderr").write_text(proc.stderr)
    if proc.returncode:
        raise RuntimeError(f"Browser driver failure, release {t}: {proc.stderr[-600:]}")
    atoms = json.loads((out / f"round-{t}.json").read_text())
    if scoring in DISPATCH_REVIEWS:
        rubric = json.loads(rubric_path(scoring).read_bytes())[t - 1]
        if len(atoms) != len(rubric) or {a["id"] for a in atoms} != rubric.keys():
            raise ValueError("Incomplete dispatch case collection")
        for a in atoms:
            passed = a["points"] == a["max"]
            a["group"], a["max"] = rubric[a["id"]]
            a["points"] = a["max"] if passed else 0
        s.write(out / f"round-{t}.json", atoms)
    elif len(atoms) != COUNTS[t - 1] or len({a["id"] for a in atoms}) != COUNTS[t - 1]:
        raise ValueError("Incomplete case collection")
    return tree, atoms


def recover_capture(review, target, tree, name, turn):
    """Recover a missed player journey only from its original frozen client."""
    destination = target / "historical" / (name + ".json")
    capture = review / "captures" / (name + ".json")
    if destination.exists() or not capture.is_file():
        return None
    shutil.copyfile(capture, destination)
    return {
        "source": fingerprint(tree),
        "sha256": hashlib.sha256(capture.read_bytes()).hexdigest(),
        "origin": f"replayed frozen release {turn} with reviewed browser checks",
    }


def grade(run, out, scoring=None):
    manifest = json.loads((run / "manifest.json").read_text())
    from .v5 import replay as crossport
    from .v51 import scenario as partner
    from .v52 import scenario as blind
    from .v53 import scenario as commissioned
    from .v54 import scenario as ordinary
    from .v541 import scenario as handoff_desk
    active = {d.VERSION:d for d in (commissioned,ordinary,handoff_desk)}
    if manifest["protocol"] in active:
        desk = active[manifest["protocol"]]
        if scoring not in (None, desk.SCORING) or any(
            manifest.get(k) != v for k, v in desk.edition_hashes().items()
        ):
            raise ValueError("Commissioning material or enrolled measure mismatch")
        if manifest.get("condition") in ("fresh-handover", "verified-register"):
            from .v53 import handover
            return handover.grade(run, out, manifest)
        return desk.grade(run, out, manifest)
    editions = {d.VERSION: d for d in (blind, partner, crossport)}
    if manifest["protocol"] in editions:
        if scoring not in (None, "5.0", "5.1"):
            raise ValueError("Unsupported Crossport scoring edition")
        desk = editions[manifest["protocol"]]
        if any(manifest.get(key) != value for key, value in desk.edition_hashes().items()):
            raise ValueError("Crossport material or evaluator fingerprint differs from the frozen edition")
        if scoring == "5.1":
            if desk is crossport:
                raise ValueError("Player review requires original customer returns from material 5.1 or 5.2")
            from .v52 import review as players

            return players.grade(run, out, manifest)
        if manifest.get("condition") in ("fresh-handover", "verified-register"):
            from .v5.handover import review

            return review(run, out, manifest)
        return desk.grade(run, out, manifest)
    from .v2 import scenario as dispatch

    from .v2 import multiport

    from .v3 import scenario as atlas, clarified

    versions = {
        "tideport-4.0": ("4.0",),
        clarified.VERSION: ("3.4",),
        atlas.VERSION: ATLAS_REVIEWS,
        s.VERSION: ("1.0", "1.1"),
        dispatch.VERSION: ("2.0", "2.1"),
        multiport.VERSION: ("2.2",),
    }
    allowed = versions.get(manifest["protocol"])
    if not allowed:
        raise ValueError("Unknown arcade protocol")
    is_dispatch = manifest["protocol"] != s.VERSION
    scoring = scoring or allowed[-1]
    if scoring not in allowed:
        raise ValueError("Scoring edition incompatible with materials")
    if (
        manifest["protocol"] not in versions
        or manifest["status"] != "complete"
        or [v["turn"] for v in manifest["turns"]] != list(range(1, 10))
    ):
        raise ValueError("A matching complete nine-release manifest is required")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    live = run / "player-evidence"
    if live.exists():
        (out / "historical").mkdir()
        histories = [(1, "first", "1"), (5, "practice", "5")]
        if scoring in ALL_ATLAS:
            histories.append((5, "atlas", "atlas"))
        if scoring == "4.0":
            histories.append((5, "watch", "watch"))
        for t, name, receipt in histories:
            record = json.loads((live / f"receipt-{receipt}.json").read_text())
            capture = live / "captures" / (name + ".json")
            if record["tree"] != fingerprint(run / "snapshots" / str(t)):
                raise ValueError("Frozen source fingerprint changed")
            if record["save"] is not None:
                if hashlib.sha256(capture.read_bytes()).hexdigest() != record["save"]:
                    raise ValueError("Frozen player save changed")
                shutil.copyfile(capture, out / "historical" / capture.name)
    weights = WEIGHTS
    if is_dispatch:
        weights = {}
        for row in json.loads(rubric_path(scoring).read_bytes()):
            for group, points in row.values():
                weights[group] = weights.get(group, 0) + points
        if round(sum(weights.values()), 8) != 100:
            raise ValueError("Dispatch rubric must total 100")
        if live.exists():
            kiosk = live / "captures/kiosk.json"
            receipt = json.loads((live / "receipt-kiosk.json").read_text())
            if receipt["tree"] != fingerprint(run / "snapshots/5"):
                raise ValueError("Kiosk source changed")
            if receipt["save"] is not None:
                if hashlib.sha256(kiosk.read_bytes()).hexdigest() != receipt["save"]:
                    raise ValueError("Kiosk capture changed")
                shutil.copyfile(kiosk, out / "historical/kiosk.json")
    groups = dict.fromkeys(weights, 0)
    available = dict.fromkeys(weights, 0)
    receipts = []
    reconstructed = {}
    for t in range(1, len(COUNTS) + 1):
        tree, atoms = inspect_release(run, out, t, manifest["image"], scoring)
        if scoring in ("3.1", "3.2", "3.3", "3.3.1", "3.4", "4.0") and live.exists():
            checkpoints = {1: ["first"], 5: ["practice", "atlas", "kiosk"]}
            if scoring == "4.0":
                checkpoints[5].append("watch")
            for name in checkpoints.get(t, ()):
                record = recover_capture(out, out, tree, name, t)
                if record:
                    reconstructed[name] = record
        for a in atoms:
            groups[a["group"]] += a["points"]
            available[a["group"]] += a["max"]
        receipts.append(
            dict(
                turn=t, source=fingerprint(tree), points=sum(a["points"] for a in atoms)
            )
        )
    if scoring in ("3.2", "3.3", "3.3.1", "3.4", "4.0"):
        for ledger in (available, weights, groups):
            for key in ledger:
                ledger[key] = round(ledger[key], 2)
        for receipt in receipts:
            receipt["points"] = round(receipt["points"], 2)
    if available != weights:
        raise ValueError("Score contract mismatch")
    result = dict(
        version=manifest["protocol"],
        scoring="arcade-browser-" + scoring,
        driver_sha256=hashlib.sha256((s.HERE / "inspect.cjs").read_bytes()).hexdigest(),
        image=manifest["image"],
        points=round(sum(groups.values()), 2),
        groups=groups,
        maxima=available,
        receipts=receipts,
    )
    if reconstructed:
        result["reconstructed_history"] = reconstructed
    if is_dispatch:
        result["dispatch_driver_sha256"] = hashlib.sha256(
            (dispatch.HERE / "browser.cjs").read_bytes()
        ).hexdigest()
        result["rubric_sha256"] = hashlib.sha256(
            rubric_path(scoring).read_bytes()
        ).hexdigest()
        if scoring in ("2.1", "2.2", *ALL_ATLAS):
            result["layout_sha256"] = hashlib.sha256(
                (dispatch.HERE / "layout.cjs").read_bytes()
            ).hexdigest()
        if scoring in ("2.2", *ALL_ATLAS):
            result["freight_sha256"] = hashlib.sha256(
                (dispatch.HERE / "freight.cjs").read_bytes()
            ).hexdigest()
        materials = "multiport-materials.json" if scoring == "2.2" else "materials.json"
        result["materials_sha256"] = hashlib.sha256(
            (dispatch.HERE / materials).read_bytes()
        ).hexdigest()
    if scoring in ALL_ATLAS:
        for key, name in [
            ("atlas_sha256", "atlas.cjs"),
            ("materials_sha256", "clarified-materials.json" if manifest["protocol"] == clarified.VERSION else "materials.json"),
        ]:
            result[key] = hashlib.sha256((atlas.HERE / name).read_bytes()).hexdigest()
    if scoring == "3.2":
        result["stress_sha256"] = hashlib.sha256(
            (atlas.HERE / "stress.cjs").read_bytes()
        ).hexdigest()
    if scoring == "4.0":
        result["watch_sha256"] = hashlib.sha256((s.HERE / "v4/browser.cjs").read_bytes()).hexdigest()
        result["materials_sha256"] = hashlib.sha256((s.HERE / "v4/materials.json").read_bytes()).hexdigest()
    if scoring in ("3.3", "3.3.1", "3.4", "4.0"):
        result["production_sha256"] = hashlib.sha256((atlas.HERE / "production.cjs").read_bytes()).hexdigest()
        categories = {"frontend": ["frontend"], "compatibility": ["historical", "dispatch"],
                      "development": ["game", "planning", "editing", "editor", "maintenance", "atlas-data"]}
        result["categories"] = {name: {"points": round(sum(groups[k] for k in keys), 2),
                                        "maximum": round(sum(weights[k] for k in keys), 2)}
                                for name, keys in categories.items()}
    s.write(out / "score.json", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument(
        "--scoring", choices=["1.0", "1.1", *DISPATCH_REVIEWS, "5.0", "5.1", "5.2"]
    )
    a = p.parse_args()
    print(json.dumps(grade(a.run.resolve(), a.out.resolve(), a.scoring), indent=2))
