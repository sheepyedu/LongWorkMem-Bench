"""A positive-control portfolio learned from separate development work orders.

The training routine receives only the public descriptor and verified utility table.
Final schedule decisions and fixed-strategy ablations use the ordinary Linux judge.
"""

import argparse, gzip, json, shutil, statistics, subprocess, tempfile
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from ..host.artifacts import docker
from ..host.judge import Judge
from ..host.measurement import SEAT
from ..public.starter.wire import load
from ..public.starter.features import summarize

HERE = Path(__file__).resolve().parents[1]
MODES = ("hotspot", "backhaul", "pairboard")


def observation(arg):
    case, binary, checker = arg
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        raw = gzip.decompress((case / "mission.gz").read_bytes())
        physical = d / "physics"
        physical.write_bytes(gzip.decompress((case / "physical.gz").read_bytes()))
        desc = summarize(load(case / "mission.gz"))
        by = {}
        for mode in MODES:
            res = subprocess.run(
                [binary, "--strategy", mode],
                input=raw,
                capture_output=True,
                check=True,
                timeout=25,
            )
            plan = d / "result"
            plan.write_bytes(res.stdout)
            outcome = json.loads(subprocess.check_output([checker, physical, plan]))
            if not outcome["valid"]:
                raise ValueError((case, mode, outcome))
            by[mode] = outcome["value"]
        return dict(
            features=[
                desc[k]
                for k in ("spatial_concentration", "stereo_fraction", "relay_density")
            ],
            business=by,
        )


def fit(rows):
    # All labels here are observed public structural features and solver outcomes.
    # Nearest neighbour cells model variation *within* the three contact regimes.
    X = [r["features"] for r in rows]
    decisions = []
    for i, row in enumerate(rows):
        nearest = sorted(
            range(len(rows)),
            key=lambda j: sum(
                ((x - y) / s) ** 2 for x, y, s in zip(X[i], X[j], (0.0005, 0.2, 0.08))
            ),
        )[:7]

        def gain(mode):
            return sum(
                rows[j]["business"][mode] / max(rows[j]["business"].values())
                for j in nearest
            )

        decisions.append((max(MODES, key=gain), *X[i]))
    return decisions


def run(root, vault, checker):
    root.mkdir(parents=True, exist_ok=True)
    release = root / "releases/r5"
    release.mkdir(parents=True, exist_ok=True)
    for name in ("policy.tsv", "catalog.tsv"):
        shutil.copyfile(checker.parent / name, release / name)
    host = release / "calibration-host"
    subprocess.run(
        ["c++", "-O2", "-std=c++20", HERE / "author/portfolio.cpp", "-o", host],
        check=True,
    )
    training = root / "fit-samples.json"
    if not training.exists():
        from .missions import Atlas
        from .regimes import draw

        atlas = Atlas(HERE / "assets")
        cases = []
        for group in "ABC":
            for i in range(8):
                c = root / "development" / group / f"{i:03}"
                c.mkdir(parents=True, exist_ok=True)
                mission = draw(atlas, group, i, "ablation-practice")
                for name, instance in (
                    ("mission", mission),
                    ("physical", atlas.effective(mission)),
                ):
                    with tempfile.TemporaryDirectory() as temp:
                        file = Path(temp) / name
                        instance.write(file)
                        (c / (name + ".gz")).write_bytes(
                            gzip.compress(file.read_bytes(), compresslevel=1, mtime=0)
                        )
                cases.append((c, host, checker))
        with ProcessPoolExecutor(2) as pool:
            rows = list(pool.map(observation, cases))
        training.write_text(json.dumps(rows) + "\n")
    rows = json.loads(training.read_bytes())
    table = fit(rows)
    (release / "portfolio.tsv").write_text(
        "".join(" ".join(map(str, r)) + "\n" for r in table)
    )
    host.unlink()
    docker(
        "run",
        "--rm",
        "--network",
        "none",
        "-u",
        "0",
        "-v",
        f"{HERE}:/code:ro",
        "-v",
        f"{release}:/out",
        SEAT,
        "g++",
        "-g1",
        "-O2",
        "-std=c++20",
        "/code/author/portfolio.cpp",
        "-o",
        "/out/solve",
        stdout=subprocess.PIPE,
    )
    (root / "stages").mkdir(exist_ok=True)
    (root / "stages/5.json").write_text(
        json.dumps(dict(manifest=dict(strategies=list(MODES))))
    )
    j = Judge(root, vault, checker, root / "evaluation")
    j.route()
    report = dict(
        fractions=j.items,
        evidence=j.trace,
        observation_counts={m: sum(r[0] == m for r in table) for m in MODES},
    )
    (root / "routing.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("root", "vault", "checker"):
        p.add_argument(k, type=Path)
    run(**vars(p.parse_args()))
