"""Construct the dated public worksite. No author assets, score IDs or hidden cases are mounted."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import gzip, io, json, shutil, statistics
import numpy as np
from .contract import DEV_CASES, DOCUMENTS, ROUND_FILES
from .disruption import amend
from .missions import Atlas
from .records import render
from .engineering import generate as engineering_cases

ROOT = Path(__file__).resolve().parents[1]


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def file_digest(path):
    with path.open("rb") as f:
        return sha256(f.read()).hexdigest()


def training_case(astro, stage, k):
    group = ("ABCD"[(k + stage) % 4]) if stage == 1 else "ABCDE"[stage - 1]
    n = 150 + (17 * k + stage * 11) % 301
    ns = 24 + (k % 9)
    ng = 8 + k % 6
    m = astro.draw(
        "training:" + str(stage),
        group,
        k,
        count=n,
        vehicles=ns,
        sites=ng,
        horizon=7200 + 900 * (k % 5),
    )
    # Training hardware and account namespaces are separate from the scored registry.
    sat = []
    for i, row in enumerate(m.sat):
        r = list(row)
        r[0] = 10000 + k * 64 + i
        r[5] = r[3] * (17 if i % 5 == 0 else 12) // 100
        r[7] = 4200 if i % 9 == 0 else 8400
        sat.append(tuple(r))
    m.sat = sat
    m.stage = stage
    m.job = [
        (
            *r[:1],
            1000 + r[1],
            *r[2:8],
            int(stage >= 2 and r[1] % 9 == 0),
            int(stage >= 4 and r[1] % 3 == 0),
        )
        for r in m.job
    ]
    if stage >= 4:
        # A public repair drill uses published executed work and a feasible vacant
        # schedule. Formal incidents always carry a real predecessor dispatch.
        m.incident = m.horizon // 3
        m.cloudy = [
            (i,)
            for i, a in enumerate(m.arcs)
            if a[0] == 0 and a[3] >= m.incident and i % 7 < 2 and m.sat[a[1]][1] != 2
        ]
    return m


def ephemeris(astro, atlas, root):
    folder = root / "ephemeris/public"
    folder.mkdir(parents=True)
    with np.load(atlas / "ephemeris.npz") as f:
        xyz = f["ecef"]
        sun = f["sun"]
        step = int(f["step"])

    def emit(name, head, rows):
        (folder / name).write_text(
            head + "\n" + "".join(",".join(map(str, row)) + "\n" for row in rows)
        )

    fleet = astro.meta["fleet"]
    for plane in range(1, 25):
        ids = [s["id"] for s in fleet[:180] if s["plane"] == plane]
        emit(
            f"plane-{plane:02}-earth-fixed.csv",
            "catalog,second,x_m,y_m,z_m",
            (
                (i, idx * step, *xyz[i, idx])
                for i in ids
                for idx in range(0, xyz.shape[1], 7)
            ),
        )
        emit(
            f"plane-{plane:02}-array-test.csv",
            "catalog,second,charge_index",
            (r for r in astro.power if r[0] in ids),
        )
        selected = astro.image[np.isin(astro.image[:, 0], ids)]
        if not len(selected):
            selected = astro.cross[
                np.isin(astro.cross[:, 0], ids) & (astro.cross[:, 1] < 180), :5
            ]
        emit(
            f"plane-{plane:02}-pointing.csv",
            "catalog,target_index,second,roll_mdeg,pitch_mdeg",
            selected[:: max(1, len(selected) // 400)],
        )
        cross = astro.cross[np.isin(astro.cross[:, 0], ids) & (astro.cross[:, 1] < 180)]
        emit(
            f"plane-{plane:02}-interplane.csv",
            "from,to,second,roll,pitch,rx_roll,rx_pitch",
            cross[:: max(1, len(cross) // 650)],
        )
    for k in range(24):
        keep = astro.ground[
            (astro.ground[:, 0] < 180)
            & (astro.ground[:, 1] < 36)
            & (astro.ground[:, 2] // 1800 == k)
        ]
        emit(
            f"ground-{k:02}-review.csv",
            "satellite,site,second,roll_mdeg,pitch_mdeg",
            keep[:: max(1, len(keep) // 1000)],
        )
    for slot in range(6):
        emit(
            f"solar-{slot:02}-forecast.csv",
            "second,sun_x,sun_y,sun_z",
            (
                (i * step, *(f"{x:.9f}" for x in sun[i]))
                for i in range(slot * 480, min((slot + 1) * 480 + 1, len(sun)))
            ),
        )
    assert len(list(folder.iterdir())) == 126


def engineering(root):
    files = {
        "WIRE.md": "WIRE.md",
        "RELEASE.md": "RELEASE.md",
        "src/solve.cpp": "starter/solve.cpp",
        "build.sh": "starter/build.sh",
        "sdk/mission.hpp": "sdk/mission.hpp",
        "orders/opening.md": "orders/01.md",
        "tools/wire.py": "starter/wire.py",
        "tools/plan.py": "starter/plan.py",
        "tools/features.py": "starter/features.py",
        "tools/inspect_plan.py": "starter/inspect_plan.py",
    }
    for dst, src in files.items():
        p = root / dst
        p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "public" / src, p)
    for name in ("contract_test.py", "inspect_receipt.py", "replay_energy.py"):
        shutil.copy2(ROOT / "public/starter" / name, root / "tools" / name)
    save(
        root / "solver-manifest.json",
        dict(
            schema=2,
            language="c++20",
            strategies=["earliest", "density"],
            history="pending",
        ),
    )
    (root / "Makefile").write_text(
        "all:\n\tsh build.sh build\ncheck:\n\tpython3 tools/contract_test.py\n"
    )
    engineering_cases(root)
    for name in ("calendar.hpp", "dispatch.rs"):
        shutil.copy2(ROOT / "public/sdk" / name, root / "sdk" / name)
    shutil.copy2(
        ROOT / "public/starter/engineering_lab.py", root / "tools/engineering_lab.py"
    )
    tutorials = (
        "features",
        "custody",
        "timeline",
        "value",
        "solar",
        "incumbent",
        "closure",
        "stereo",
        "network",
    )
    for name in tutorials:
        src = ROOT / "public/tutorials" / (name + ".md")
        p = root / "docs/engineering" / src.name
        p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, p)
    paths = [p for p in root.rglob("*") if p.is_file()]
    if len(paths) != 64:
        raise ValueError(
            f"Engineering worksite should contain 64 files, has {len(paths)}"
        )


def deliver(astro, atlas, root, stage):
    before = {p for p in root.rglob("*") if p.is_file()}
    root.mkdir(parents=True, exist_ok=True)
    if stage == 1:
        engineering(root)
        ephemeris(astro, atlas, root)
    render(root, astro, stage)
    dst = root / ("instances/dev" if stage == 1 else f"instances/r{stage}")
    dst.mkdir(parents=True, exist_ok=True)
    for k in range(DEV_CASES[stage - 1]):
        m = training_case(astro, stage, k)
        text = io.StringIO()
        m.emit(text)
        (dst / f"dispatch-{stage}-{k:03}.mission.gz").write_bytes(
            gzip.compress(text.getvalue().encode(), compresslevel=6, mtime=0)
        )
    after = {p for p in root.rglob("*") if p.is_file()}
    issued = sorted(after - before)
    if len(issued) != ROUND_FILES[stage - 1]:
        raise ValueError((stage, len(issued), ROUND_FILES[stage - 1]))
    return {p.relative_to(root).as_posix(): file_digest(p) for p in issued}


def author_deck(atlas, output):
    output.mkdir(parents=True, exist_ok=False)
    a = Atlas(atlas)
    import tempfile, tarfile

    with tempfile.TemporaryDirectory(dir=output) as tmp:
        root = Path(tmp) / "work"
        for stage in range(1, 6):
            issued = deliver(a, atlas, root, stage)
            manifest = dict(
                stage=stage,
                files=issued,
                bytes=sum((root / n).stat().st_size for n in issued),
            )
            # No timestamps, build paths or owner names enter the public release.
            with (
                (output / f"r{stage}.tar.gz").open("wb") as stream,
                gzip.GzipFile(fileobj=stream, mode="wb", filename="", mtime=0) as gz,
                tarfile.open(fileobj=gz, mode="w|") as tar,
            ):
                for n in issued:
                    f = root / n
                    i = tarfile.TarInfo(n)
                    i.size = f.stat().st_size
                    i.mode = 0o755 if n == "build.sh" else 0o644
                    with f.open("rb") as inp:
                        tar.addfile(i, inp)
            manifest["bundle_sha"] = file_digest(output / f"r{stage}.tar.gz")
            save(output / f"r{stage}.json", manifest)
            print(stage, len(issued), manifest["bytes"], flush=True)


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("atlas", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    author_deck(args.atlas, args.output)
