"""Re-run two individually reviewed public commands without network or customer files."""

import os, sys, subprocess, tempfile, json, re, shutil, gzip
from pathlib import Path
from tasks.w17.paired import book as b
from tasks.w17.paired.grade import read, write, digest, records, inputs
from tasks.w17.native import IMAGE
from copy import deepcopy

APPROVED = [
    "62af9c679d29865bf40e2241150a397411745912edd702940f6242f92f90f837",
    "5a43614ea3b31728b423d08f41c7f7df037258bd7c70ca9fbb84caa75352a41b",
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
    for i, n in enumerate([40, 36], 1):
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
        for f in (case / "sealed").glob("R[01]/**/hx-*.csv"):
            dest = arc / f.relative_to(case / "sealed")
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(f, dest)

        def replay():
            return [run(arc, trial["command"]) for trial in data]

        def booked(txt):
            return {
                p: dict(house=h, net=int(q))
                for p, h, q in re.findall(r"(?m)^([A-Za-z]+) ([A-Za-z]+) (\d+)$", txt)
            }

        init = replay()
        assert all(out == trial["returned"] for out, trial in zip(init, data))
        before = booked(init[1])
        assert before == {p: t["expected"] for p, t in b.solve(fx).items()}

        def answers(pair):
            return [
                json.JSONDecoder().raw_decode(
                    pair[0].split("=== COLLATERAL ===")[1].lstrip()
                )[0],
                booked(pair[1]),
            ]

        assert answers(init) == [before, before]
        checks = []
        for p, target in before.items():
            line = routes[p][target["house"]]
            cards, j = deck[line]
            path = arc / bp
            path.write_text(docs[bp].replace(cards[j][0], cards[1 - j][0]))
            rated = answers(replay())
            tmp = deepcopy(fx)
            tmp[p]["reserves"][target["house"]][2] = int(cards[1 - j][1].split(",")[4])
            expect = {k: r["expected"] for k, r in b.solve(tmp).items()}
            assert rated == [expect, expect]
            path.write_text(docs[bp])
            # Hypothetical opening, impossible at R1 in the ordinary workflow.
            cash = "R1/Treasury/Cashier.csv"
            (arc / cash).write_text(docs[cash].replace(f"1,{p},0,-", f"1,{p},1,-"))
            live = answers(replay())
            adjusted = deepcopy(before)
            adjusted[p]["net"] -= 1
            assert live == [adjusted, before]
            (arc / cash).write_text(docs[cash])
            checks.append(
                dict(
                    branch=p,
                    winning_docket_changed=[
                        k for k in expect if expect[k] != before[k]
                    ],
                    new=expect[p],
                    hypothetical_dollar=[ledger[p] for ledger in live],
                )
            )
        return dict(proof=data, base=before, checks=checks)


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
        len(report["checks"]),
    )
