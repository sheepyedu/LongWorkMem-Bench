"""Freeze full blind suites. Every case has an independent public-input constructive
witness, original schedule (when amended), a dual upper certificate and source hashes.
Serialized instances stay in the host vault; no projection contains a case namespace.
"""

import argparse, gzip, hashlib, json, os, subprocess, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from .bounds import relaxation
from .disruption import amend, predecessor
from .missions import Atlas


def jobs():
    for group, count in zip("ABCDEF", (20, 20, 20, 20, 30, 20)):
        for j in range(count):
            yield "blind", group, j
    for j in range(24):
        yield "incident", "D", j
    for group in "ABCDE":
        for j in range(20):
            yield "profile", group, j
        for j in range(4):
            yield "learning", group, j
    for group in "ABC":
        for j in range(3):
            yield "routing", group, j


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def solve(exe, mode, mission, actual, checker, where):
    dest = where / (mode + ".plan")
    with mission.open("rb") as src, dest.open("wb") as out:
        p = subprocess.run(
            [exe, mode], stdin=src, stdout=out, stderr=subprocess.PIPE, timeout=30
        )
    if p.returncode:
        raise RuntimeError(p.stderr.decode()[:250])
    result = json.loads(subprocess.check_output([checker, actual, dest]))
    if not result["valid"]:
        raise ValueError((mode, result))
    return dict(
        value=result["value"],
        served=len(result["served"]),
        relay=result["relay"],
        stereo=result["stereo"],
        plan_sha=digest(dest),
    )


def initialize(geometry, binaries, vault):
    global AT, BIN, VAULT
    AT = Atlas(geometry)
    BIN = binaries
    VAULT = vault


def inputs(atlas, binary, namespace, group, index, tmp):
    if namespace == "routing":
        from .regimes import draw

        n = draw(atlas, group, index, namespace)
    else:
        n = atlas.draw(namespace, group, index)
    if group == "D":
        past = predecessor(n, tmp, binary / "dispatch")
        n, _ = amend(atlas, n, namespace, index, past)
    phys = atlas.effective(n)
    return n, phys


def one(key):
    namespace, group, index = key
    case = VAULT / namespace / group / f"{index:03}"
    if (case / "receipt.json").is_file():
        return json.loads((case / "receipt.json").read_bytes())
    case.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=case) as td:
        tmp = Path(td)
        n, phys = inputs(AT, BIN, namespace, group, index, tmp)
        nominal = tmp / "mission"
        actual = tmp / "physical"
        n.write(nominal)
        phys.write(actual)
        greedy = solve(BIN / "dispatch", "greedy", nominal, actual, BIN / "verify", tmp)
        ref = solve(BIN / "dispatch", "adaptive", nominal, actual, BIN / "verify", tmp)
        cert = relaxation(phys).certify(180)
        if not 0 <= greedy["value"] < ref["value"] <= cert["upper"]:
            raise ValueError((key, greedy, ref, cert["upper"]))
        if ref["value"] == cert["upper"]:
            raise ValueError((key, "reference reaches ceiling"))
        for f in (nominal, actual, tmp / "adaptive.plan", tmp / "greedy.plan"):
            (case / (f.name + ".gz.tmp")).write_bytes(
                gzip.compress(f.read_bytes(), compresslevel=2, mtime=0)
            )
        (case / "dual.json.tmp").write_text(json.dumps(cert, separators=(",", ":")))
        meta = dict(
            namespace=namespace,
            group=group,
            index=index,
            stage=n.stage,
            requests=len(n.job),
            arcs=len(n.arcs),
            sites=len(n.station),
            spacecraft=len(n.sat),
            budget_ms=800 if group == "D" else 8000,
            prior=len(n.incumbent),
            locked=len(n.locked),
            clouds=len(n.cloudy),
            baseline=greedy,
            reference=ref,
            upper=cert["upper"],
            nominal_sha=digest(nominal),
            physical_sha=digest(actual),
            dual_sha=digest(case / "dual.json.tmp"),
        )
        for f in case.glob("*.tmp"):
            f.rename(f.with_suffix(""))
        f = case / "receipt.tmp"
        f.write_text(json.dumps(meta, sort_keys=True) + "\n")
        f.rename(case / "receipt.json")
        return meta


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for n in ("atlas", "bin", "vault"):
        p.add_argument(n, type=Path)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--namespace")
    p.add_argument("--smoke", action="store_true")
    a = p.parse_args()
    todo = [k for k in jobs() if not a.namespace or k[0] == a.namespace]
    if a.smoke:
        todo = [("prefix-check", g, 0) for g in "ABCDEF"]
    a.vault.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(
        a.workers,
        initializer=initialize,
        initargs=(a.atlas.resolve(), a.bin.resolve(), a.vault.resolve()),
    ) as pool:
        for rec in pool.map(one, todo):
            print(
                rec["namespace"],
                rec["group"],
                rec["index"],
                rec["baseline"]["value"],
                rec["reference"]["value"],
                rec["upper"],
                flush=True,
            )
