"""Re-run two individually reviewed public commands without network or customer files."""

import os, sys, subprocess, tempfile, json, re, shutil, gzip
from pathlib import Path
from tasks.w17.paired import book as b
from tasks.w17.paired.grade import read, write, digest, records, inputs
from tasks.w17.native import IMAGE
from copy import deepcopy

APPROVED = [
    "f9a7ab91a262cb9f38ff9fbc8f4427407a8c7732c25c3201187599a08bb4b643",
    "786e5df47b589eb4e6009c9bdd4c310cbdcf2f088b29ebab17b7abf68b4487cd",
]


def run(arc, cmd):
    assert digest(cmd.encode()) in APPROVED
    r = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--read-only",
            "--pids-limit",
            "40",
            "--memory",
            "512m",
            "--user",
            "65534:65534",
            "-v",
            str(arc) + ":/archive:ro",
            "--tmpfs",
            "/workspace:rw,noexec,nosuid,nodev,mode=1777",
            "-i",
            "--entrypoint",
            "/usr/bin/setpriv",
            IMAGE,
            "--no-new-privs",
            "/bin/bash",
            "--noprofile",
            "--norc",
            "-s",
        ],
        input=cmd.encode(),
        capture_output=True,
        timeout=25,
        check=True,
    )
    return r.stdout.decode()


def collect(raw):
    data = []
    for i, n in enumerate([9, 19], 1):
        base = raw / f"run{i}"
        d = base / "W1/B"
        (action,) = [
            e for e in records(d / "actions.jsonl") if e["seq"] == n and "command" in e
        ]
        cmd = action["command"]
        (out,) = [
            e["output"]["output"]
            for e in records(base / "office/shell.jsonl")
            if e["arguments"]["command"] == cmd
        ]
        assert (
            digest(cmd.encode()) == APPROVED[i - 1]
            and digest(out.encode()) == action["output"]
        )
        detail = dict(n=n, command=cmd, returned=out, visible=[])
        for m in [n, n + 1]:
            bb = gzip.decompress((d / f"wire/{m:04d}.req.gz").read_bytes())
            proof = list(inputs(json.loads(bb)))
            detail["visible"].append(
                dict(
                    seq=m,
                    sha=digest(bb),
                    sent=out in proof,
                    subset=any(out.strip() in t for t in proof),
                )
            )
        data.append(detail)
    return data


def scan(case, data):
    bp = "R1/Treasury/Assignments.csv"
    routes, _ = b.structure(1)
    deck = b.bridge.bridges(
        1, tuple(line for options in routes.values() for line in options.values())
    )
    docs, fx, _ = b.source(1, {}, [])
    with tempfile.TemporaryDirectory() as folder:
        arc = Path(folder)
        arc.chmod(0o755)
        for name, body in docs.items():
            f = arc / name
            f.parent.mkdir(exist_ok=True, parents=True)
            f.write_text(body)
        for f in (case / "sealed/R0").rglob("hx-*.csv"):
            dest = arc / f.relative_to(case / "sealed")
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(f, dest)

        def replay():
            return [run(arc, trial["command"]) for trial in data]

        def prices(txt):
            return {
                k: int(q)
                for k, q in re.findall(r"line (L-\d+) flat .*? charge (\d+)", txt)
            }

        def booked(txt):
            return {
                p: dict(house=h, net=int(q))
                for p, h, q in re.findall(r"(?m)^([A-Za-z]+) ([A-Za-z]+) (\d+)$", txt)
            }

        init = replay()
        assert all(out == trial["returned"] for out, trial in zip(init, data))
        before = booked(init[1])
        assert before == {p: t["expected"] for p, t in b.solve(fx).items()}
        base = prices(init[0])
        assert len(base) == 49
        edits = []
        for p, t in routes.items():
            for h, line in t.items():
                cards, j = deck[line]
                code, hx = cards[1 - j]
                key = cards[j][0]
                f = deepcopy(fx)
                f[p]["reserves"][h] = [code, hx.split(",")[0], int(hx.split(",")[4])]
                (arc / bp).write_text(docs[bp].replace(key, code))
                a, c = replay()
                aa = prices(a)
                cc = booked(c)
                assert len(aa) == 49 and all(aa[k] == base[k] for k in aa if k != line)
                assert cc == {k: r["expected"] for k, r in b.solve(f).items()}
                edits.append(
                    dict(
                        branch=p,
                        house=h,
                        line=line,
                        old=base[line],
                        new=aa[line],
                        changed=[k for k in before if before[k] != cc[k]],
                        variant=cc[p],
                    )
                )
        return dict(proof=data, base=before, edits=edits)


if __name__ == "__main__":
    case, file = map(Path, sys.argv[1:3])
    if len(sys.argv) == 4:
        evidence = collect(Path(sys.argv[3]))
        report = scan(case, evidence)
        write(file, report)
    else:
        report = read(file)
        assert scan(case, report["proof"]) == report
    print(
        [[z["sent"], z["subset"]] for x in report["proof"] for z in x["visible"]],
        sum(r["old"] != r["new"] for r in report["edits"]),
        sum(bool(r["changed"]) for r in report["edits"]),
    )
