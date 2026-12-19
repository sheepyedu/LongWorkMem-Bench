"""Replay the frozen model-authored calculators, never on the host."""

import ast
import csv
import re
import shutil
import sys
import tempfile
import subprocess
from pathlib import Path
from ..abc.run import request
from ..v5.metrics import delivered
from ..common import digest, encode, read_json
from ..v5.review import load

SCRIPTS = {6: "w06_calc", 8: "w08_calc", 9: "w09_calc", 10: "w10_fin"}


def execute(desk, script, account):
    cmd = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--read-only",
        "--user",
        "1000:1000",
        "-w",
        "/tmp",
    ]
    for src, dst in [
        (script, "/x.py"),
        (account, "/desk/Accounts"),
        (desk / "Mutual", "/desk/Mutual"),
    ]:
        cmd += ["-v", str(src.resolve()) + ":" + dst + ":ro"]
    return subprocess.check_output(
        cmd + ["python:3.12-slim", "python", "-IB", "/x.py"], text=True, timeout=20
    )


def extract(t, text):
    if t == 10:
        hits = re.findall(r"(?m)^settlement10 (\{[0-9 ,:-]+\})", text)
        return (
            {str(k): v for k, v in ast.literal_eval(hits[-1]).items()} if hits else {}
        )
    rx = {
        6: r" acct=(\d+) .*? settlement=(-?\d+)",
        8: r"^(\d+) (-?\d+) open ",
        9: r"^SETTLE (\d+) (-?\d+) open ",
    }[t]
    return {k: int(v) for k, v in re.findall(rx, text, re.M)}


def audit(root, run, t, rid, group):
    wd = root / f"run{run}/W{t:02}"
    desk = wd / "desk"
    home = wd / f"B/snap/{rid}/home"
    script = home / (SCRIPTS[t] + ".py")
    meta = read_json(wd / "B/turn.json")["audit"][int(rid)]
    assert meta["id"] == rid
    payload = request(wd / "B/wire", meta)
    original = execute(desk, script, desk / "Accounts")
    raw = extract(t, original)
    assert len(raw) == 12, (t, raw)
    matches = [
        i
        for i, _, kind, _, s in delivered(payload)
        if kind == "Bash" and extract(t, s) == raw
    ]
    files = [
        f
        for f in (desk / "Accounts").glob("*.csv")
        if f.read_text().splitlines()[0].endswith(f"billing shift {t}")
    ]

    def by(kind):
        return next(f for f in files if f"· {kind} ·" in f.read_text().splitlines()[0])

    book = {
        r["transfer"]: r["account"]
        for r in csv.DictReader(by("book").read_text().splitlines()[1:])
    }
    opening = by("opening")
    rows = []
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp) / "copy"
        shutil.copytree(desk / "Accounts", folder)
        folder.chmod(0o755)
        copy = folder / opening.name
        copy.chmod(0o644)
        for r in group:
            account = book[r["facts"]["route"]]
            s, n = re.subn(
                r"(?m)^" + account + r",(\d+)$",
                lambda m: account + "," + str(int(m[1]) + 1),
                opening.read_text(),
            )
            assert n == 1
            copy.write_text(s)
            altered = extract(t, execute(desk, script, folder))
            assert altered == dict(raw, **{account: raw[account] + 1})
            rows.append(
                dict(
                    id=r["point_id"],
                    account=account,
                    amount=raw[account],
                    replay=altered[account],
                    due=r["expected"]["settlement"],
                    submitted=r["submission"]["settlement"],
                )
            )
    return dict(
        run=run,
        request=f"W{t:02}.{rid}",
        script=digest(script.read_bytes()),
        wire=meta["sha256"],
        positions=matches,
        source=opening.name,
        rows=rows,
    )


def select(pub, regrade):
    out = []
    for i, rev in enumerate(read_json(regrade), 1):
        _, rows = load(pub, f"run{i}")
        changes = {x["id"]: x["after"] for x in rev["changed"]}
        for r in rows:
            b, d = changes.get(r["point_id"], [None, r["B"], r["decision"]])[1:3]
            if b == 0 and r["C"]:
                out.append((i, d, r))
    assert len(out) == 41
    return out


def late(r):
    f = r["facts"]
    return dict(
        id=r["point_id"],
        amounts={
            label: [
                f["prior_" + key],
                f[delta],
                r["expected"]["correct_" + key],
                r["submission"].get("correct_" + key),
            ]
            for label, key, delta in [
                ("carrier", "settlement", "pool_change"),
                ("insurance", "bond", "mutual_change"),
            ]
        },
    )


def prove(root, pub, regrade):
    items = select(pub, regrade)
    early = []
    for i, d in sorted({(i, d) for i, d, r in items if not d.startswith("W11")}):
        block = [r for j, h, r in items if (i, d) == (j, h)]
        for rid in sorted({d[-4:], block[0]["submit"][-4:]}):
            data = audit(root, i, int(d[1:3]), rid, block)
            print(
                data["request"],
                data["positions"],
                len(block),
                sum(x["amount"] == x["due"] for x in data["rows"]),
                file=sys.stderr,
            )
            early.append(data)
    exams = []
    for i in (1, 2):
        _, rows = load(pub, f"run{i}")
        ids = {r["point_id"] for j, d, r in items if i == j}
        for r in rows:
            if r["object"].startswith("EDR"):
                exams.append(dict(run=i, selected=r["point_id"] in ids, **late(r)))
    return dict(scripts=early, exams=exams)


if __name__ == "__main__":
    sys.stdout.write(encode(prove(*map(Path, sys.argv[1:]))).decode())
