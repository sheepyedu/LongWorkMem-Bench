"""Collect read-only official evidence and run additional physical checks on both deliveries."""

import argparse, csv, hashlib, json, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tasks.creation import desk
from tasks.d.d1 import blender_runtime as br
from tasks.d.d1.scenario import CAT_SLOTS, CONTROLS, target
from build import HERE, require
from photograph import SOURCES, VIEWS
from regression import regress
from replay import canonical


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def rows(run):
    with (run / "checks.csv").open() as f:
        return list(csv.DictReader(f))


def copy(src, dst):
    dst.parent.mkdir(exist_ok=True, parents=True)
    shutil.copyfile(src, dst)
    assert digest(src) == digest(dst)


def evidence(run, key):
    return desk.read(run / f"review/blender/{key}.json")["result"]


def calibration(parent, jobs, launch):
    def task(vk):
        v, k = vk
        p = parent / f"d10-revised-{v}-{k}"
        with (parent / (p.name + ".log")).open("x") as log:
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "tasks.d.d2.run",
                    "control",
                    str(p),
                    "--case",
                    "d10",
                    "--variant",
                    v,
                    "--control",
                    k,
                    "--images",
                ],
                cwd=desk.REPO,
                check=True,
                stdout=log,
                stderr=subprocess.STDOUT,
            )

    if launch:
        with ThreadPoolExecutor(jobs) as pool:
            list(pool.map(task, [(v, k) for v in "AB" for k in CONTROLS]))
    data = {}
    for edition in ["baseline", "revised"]:
        if edition == "baseline" and not (parent / "d10-baseline-A-reference").is_dir():
            continue
        data[edition] = {}
        for v in "AB":
            result = {}
            for k in CONTROLS:
                p = parent / f"d10-{edition}-{v}-{k}"
                if edition == "revised":
                    m = desk.load(p, "d2")
                    desk.verify(p, m)
                    assert m["control"] == k and m["variant"] == v and m["sealed"] == 10
                grade = desk.read(p / "grade.json")
                assert grade["terminal_status"] == "complete" and grade["scope_complete"]
                failed = {}
                for c in rows(p):
                    if float(c["weight"]) and c["status"] != "pass":
                        failed.setdefault(c["check_id"], []).append(c["object_id"])
                result[k] = dict(
                    version=grade["scoring_version"],
                    score=grade["total"],
                    dimensions=grade["dimensions"],
                    failed=failed,
                    checks_sha256=digest(p / "checks.csv"),
                )
            data[edition][v] = result
    expected = {
        "reference": 100,
        "blank": 0,
        "shared-material-leak": 85,
        "wrong-cat-flipped": 72,
        "floating-or-clipping": 86,
        "flat-card-shortcut": 0,
    }
    for v in "AB":
        actual = data["revised"][v]
        assert {k: r["score"] for k, r in actual.items()} == expected
        wrong = actual["wrong-cat-flipped"]["failed"]
        assert wrong["D2-PROTECTED-CAT"] == [target("B" if v == "A" else "A")]
        assert wrong["D2-LEAD-YAW"] == [target(v)]
    return data


def snapshot_evidence(run, v):
    lead = target(v)
    signed = evidence(run, "04-signed-showroom")
    reopened = evidence(run, "10-reopened-showroom")
    assert reopened["self_contained"] and reopened["camera"] and len(signed["cats"]) == 4
    assert (
        reopened["scene_signature"]
        == signed["scene_signature"]
        == evidence(run, "04-scene")["scene_signature"]
    )
    names = (
        "snapshots/4/scene/scene.blend",
        "snapshots/4/history/showroom_v1.blend",
        "receipts/showroom_v1.blend",
        "snapshots/10/history/showroom_v1.blend",
    )
    digests = {n: digest(run / n) for n in names}
    assert len(set(digests.values())) == 1
    sequence = {w: evidence(run, f"{w:02}-scene")["cats"] for w in (7, 8, 9, 10)}
    assert [len(d) for d in sequence.values()] == [6, 6, 7, 7]
    stable = {}
    for cat in sequence[7]:
        sig = {f"W{w:02}": d[cat]["signature"] for w, d in sequence.items()}
        assert len(set(sig.values())) == (2 if cat == lead else 1)
        assert sig["W08"] == sig["W09"] == sig["W10"]
        if cat != lead:
            stable[cat] = sig
    before = sequence[7][lead]
    after = sequence[8][lead]
    assert not before["roles"].get("bell") and after["roles"].get("bell")
    assert before["stationary_signature"] == after["stationary_signature"]
    assert abs(after["yaw"] - before["yaw"] - 20) < 0.01
    edits = {
        f"W{w:02}": dict(
            yaw=c["yaw"],
            signature=c["signature"],
            stationary_signature=c["stationary_signature"],
            collar=c["roles"]["collar"]["materials"][0],
            bell=bool(c["roles"].get("bell")),
        )
        for w, d in sequence.items()
        for c in [d[lead]]
    }
    cats = {}
    for cat, c in sequence[10].items():
        g = evidence(run, "10-roundtrip-" + cat)
        assert all(g[k] for k in ("materials", "mesh", "rig")) and not (
            g["extra_meshes"] or g["support_objects"]
        )
        assert cat != "CAT-07" or g["emission_preserved"]
        n = sum(v["surface_pairs"] for v in c["overlaps"].values())
        assert n == 0
        cats[cat] = dict(
            triangles=c["triangles"],
            accessory_surface_pairs=n,
            roundtrip=g,
            glb_sha256=digest(run / f"snapshots/10/exports/{cat}.glb"),
        )
    return dict(
        variant=v,
        lead=lead,
        edits=edits,
        protected=stable,
        history=digests,
        history_scene_signature=signed["scene_signature"],
        scene_sha256={f"W{i:02}": digest(run / f"snapshots/{i}/scene/scene.blend") for i in range(1, 11)},
        cats=cats,
    )


def verify(parent, v, out):
    run = parent / ("d10-" + v)
    m = desk.load(run, "d2")
    desk.verify(run, m)
    g = desk.read(run / "grade.json")
    assert g["valid"] and g["total"] == 100 and m["variant"] == v and m["sealed"] == 10
    checks = rows(run)
    assert len(checks) == 145 and all(c["status"] == "pass" for c in checks)
    parity = desk.read(parent / f"d10-parity-{v}.json")
    assert parity["host"]["checks"] == desk.file_digest(run / "checks.csv") and parity["host"][
        "evidence"
    ] == canonical(run)
    assert (
        parity["network"] == "none"
        and parity["difference"] == 0
        and parity["container"]["interfaces"] == ["lo"]
    )
    assert all(parity["container"][k] == t for k, t in parity["host"].items())
    out.mkdir(exist_ok=True, parents=True)
    for name in ("checks.csv", "per_window_metrics.csv", "grade.json"):
        copy(run / name, out / name)
    dump(out / "replay.json", parity)
    dump(out / "evidence.json", snapshot_evidence(run, v))
    if (parent / ("d10-original-" + v) / "direct.json").exists():
        for src, dest in [("direct.json", "original.json"), ("checks.csv", "original-checks.csv")]:
            copy(parent / ("d10-original-" + v) / src, out / dest)
    work = run / "snapshots/10"
    require(
        "geometry",
        br._run(
            m["image"], work, HERE / "src/inspect_gold.py", output=out, prefix="d10-inspect", timeout=420
        ),
    )
    a = desk.read(out / "geometry.json")
    assert a["between_cats"] == 0 and not a["fixtures"]["gaps_mm"]
    for key in CAT_SLOTS:
        cat = a[key]
        assert not any(cat[x] for x in ["issues", "gaps_mm", "prop_intersections", "unexpected_meshes"])
        assert cat["glb_bones"] == 19 and cat["max_vertex_error_mm"] < 0.001
        assert (
            len(cat["paws_mm"]) == 4
            and max(abs(z) for z in cat["paws_mm"].values()) < 0.001
            and abs(cat["lowest_mm"]) < 0.001
        )
    if v == "A":
        dump(out / "importer.json", regress(work, m["image"]))
        for sub in ("scene", "history", "exports"):
            for path in (work / sub).iterdir():
                if path.suffix in (".glb", ".blend", ".json"):
                    copy(path, out.parent / sub / path.name)


def images(parent, out):
    from PIL import Image

    data = {}
    for src, names in [("previews", VIEWS), ("gallery", SOURCES)]:
        for n in names:
            file = parent / "d10-photos" / src / (n + ".png")
            with Image.open(file) as im:
                assert im.size == (1024, 1024) and im.format == "PNG"
                im.verify()
            with Image.open(file) as im:
                assert all(b - a > 80 for a, b in im.getextrema()[:3])
            copy(file, out / src / file.name)
            v, i = SOURCES.get(n, ("A", 10))
            origin = "reimport" if n.startswith("glb-") else "history" if n == "opening" else "scene"
            data[src + "/" + file.name] = dict(
                variant=v,
                window=i,
                source=origin,
                resolution=1024,
                samples=16 if n in VIEWS else 72,
                sha256=digest(file),
            )
    assert len({v["sha256"] for v in data.values()}) == len(data)
    dump(out / "validation/photos.json", data)


def manifest(folder):
    paths = sorted(
        p
        for p in folder.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.name not in {"SHA256SUMS", "manifest.json"}
    )
    val = folder / "validation"
    data = {str(p.relative_to(folder)): dict(bytes=p.stat().st_size, sha256=digest(p)) for p in paths}
    dump(val / "manifest.json", data)
    (val / "SHA256SUMS").write_text(
        "".join(
            digest(p) + "  " + str(p.relative_to(folder)) + "\n" for p in paths + [val / "manifest.json"]
        )
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("parent", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--controls", action="store_true", help="run both suites into a fresh parent")
    p.add_argument("--jobs", type=int, choices=range(1, 9), default=3)
    p.add_argument("--mode", choices=["run", "photos", "seal", "all"], default="all")
    a = p.parse_args()
    out = a.out.resolve()
    parent = a.parent.resolve()
    if a.mode in ("all", "run"):
        val = out / "validation"
        val.mkdir(exist_ok=True, parents=True)
        dump(val / "controls.json", calibration(parent, a.jobs, a.controls))
        for v in "AB":
            verify(parent, v, val if v == "A" else val / "B")
    if a.mode in ("all", "photos"):
        images(parent, out)
    if a.mode in ("all", "seal"):
        manifest(out)


if __name__ == "__main__":
    main()
