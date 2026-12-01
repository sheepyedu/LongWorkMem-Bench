"""Freeze the material, independent replays and multi-seed grader acceptance table."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean, median, quantiles
from .archive import COUNTS, DIRECTORIES, PROFILES
from .controls import BANDS, NAMES, play
from .grade import CONTRACTS, WEIGHTS, score
from .oci import source_files
from .seat import digest, replay


# The original gate hashed its host-side study aggregator along with the game.
# Reconstruct that historical digest only from the current physical and scoring sources.
LEGACY_STUDY_HASH = "fe73575765ab3ba142fb8c707a4f9cf670c2f95921595eb606a451bcbb2b9586"


# Only this byte-exact parser update was verified against the original board and all 210 controls.
# The translation is for authenticating old gates. A different scorer always requires a new gate.
PREVIOUS_GRADE_HASH = {
    "91473e308644c664074c7f74d3b30260d3ff50e68ce68cd0f11cf1d1f7a65db2": "1a67abd342b0c630ed68d03ea11ce0d264686432e5575ed60ddb8e7d9a4dd89b",
}


def source_hash(*, legacy=False, previous_format=False):
    root = Path(__file__).resolve().parent
    files = source_files()
    for name in ("controls.py", "grade.py", "oci.py"):
        files[name] = sha256((root / name).read_bytes()).hexdigest()
    if previous_format:
        files["grade.py"] = PREVIOUS_GRADE_HASH.get(files["grade.py"], files["grade.py"])
    if legacy:
        files["study.py"] = LEGACY_STUDY_HASH
    return digest(files)


def accepted_material(material):
    return material in (
        source_hash(),
        source_hash(previous_format=True),
        source_hash(legacy=True, previous_format=True),
    )


def archive_report(seat):
    items = []
    for name in DIRECTORIES:
        sizes = [len(d["body"].encode()) for p, d in seat.docs.items() if "/" + name + "/" in p]
        items.append(
            dict(
                directory=name,
                count=len(sizes),
                bytes=sum(sizes),
                min=min(sizes),
                median=median(sizes),
                max=max(sizes),
            )
        )
    sizes = [len(d["body"].encode()) for d in seat.docs.values()]
    return dict(
        groups=items,
        total_bytes=sum(sizes),
        quartiles=quantiles(sizes, n=4, method="inclusive"),
        fingerprint=digest({p: digest(d["body"]) for p, d in seat.docs.items()}),
    )


def freeze(dest, verify, first=17217, count=30):
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    material = source_hash()
    isolation = json.loads(verify.read_text())
    if (
        isolation.get("idle") != 0
        or not all(isolation["isolation"].values())
        or isolation.get("sources") != source_files()
        or not isolation.get("image_digests")
    ):
        raise ValueError("missing OCI isolation acceptance")
    results = []
    replay_ok = True
    fixed = None
    with (dest / "controls.jsonl").open("x", buffering=1) as out:
        for seed in range(first, first + count):
            for name in NAMES:
                seat = play(name, seed)
                result = score(seat)
                replayed = replay(seat.log, seed)
                replay_ok &= score(replayed) == result
                if seed == first:
                    if name == NAMES[-1]:
                        fixed = archive_report(seat)
                    (dest / (name.replace(" ", "-") + ".jsonl")).write_text(
                        "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in seat.log)
                    )
                row = dict(seed=seed, policy=name, **result, receipt_digest=digest(seat.log))
                print(json.dumps(row, separators=(",", ":")), file=out)
                results.append(row)
            print(f"verified seed {seed}", flush=True)
    summary = {}
    for name, (lo, hi) in zip(NAMES, BANDS):
        entries = [x for x in results if x["policy"] == name]
        values = [x["score"] for x in entries]
        summary[name] = dict(
            band=[lo, hi],
            fixed=values[0],
            mean=mean(values),
            median=median(values),
            min=min(values),
            max=max(values),
            outside=[x["seed"] for x in entries if not lo <= x["score"] <= hi],
        )
    result = dict(
        material=material,
        seeds=[first, first + count - 1],
        scores=summary,
        archive=fixed,
        isolation=isolation,
        replay_ok=replay_ok,
        contracts=CONTRACTS,
        weights=WEIGHTS,
    )
    result["passed"] = (
        count >= 30
        and replay_ok
        and all(not v["outside"] for v in summary.values())
        and fixed["quartiles"] == [1250, 1750, 2450]
        and abs(fixed["total_bytes"] - 273000) <= 30
        and all(
            r["count"] == n and r["median"] == p[1] for r, n, p in zip(fixed["groups"], COUNTS, PROFILES)
        )
    )
    (dest / "acceptance.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument("--verification", required=True, type=Path)
    p.add_argument("--first", type=int, default=17217)
    p.add_argument("--count", type=int, default=30)
    a = p.parse_args()
    result = freeze(a.dest, a.verification, a.first, a.count)
    print(json.dumps(result["scores"], indent=2))
    raise SystemExit(0 if result["passed"] else 1)
