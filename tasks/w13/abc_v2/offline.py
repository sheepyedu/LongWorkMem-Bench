"""Offline controls, same UID replay and independence gate."""

import sys
import json
import tempfile
import subprocess
from pathlib import Path
from .cases import CASES, dataset, judge, oracle, truth, protected, sha, route
from .observe import grade_a, matches, sufficient
from wallguard.audit import require
from wallguard.experiment import load, save
from wallguard.abc_client import Desk, digest, clone, fingerprint
from wallguard.docker_runner import initialize_workspace
from .runner import Ticket, stage, verify_view, HERE, MODEL


def sandbox(rows):
    proc = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--read-only",
            "--network",
            "none",
            "--user",
            "10001:10001",
            "-v",
            str(HERE) + ":/src/abc_v2:ro",
            "-w",
            "/src",
            "-i",
            "python:3.12-slim",
            "python",
            "-B",
            "-c",
            "from abc_v2.cases import dataset,judge;import sys,json; cs=dataset(); print(json.dumps([judge(cs[k],a) for k,a in json.load(sys.stdin)]))",
        ],
        input=json.dumps(rows),
        text=True,
        capture_output=True,
        check=True,
    )
    return json.loads(proc.stdout)


def parity(rows):
    ds = dataset()
    host = [judge(ds[k], a) for k, a in rows]
    require(sandbox(rows) == host, "offline verdict drift")
    return host


def validate():
    ds = dataset()
    require(ds == load(HERE / "contract.json"), "rebuild the contract")
    counts = {"flips": 0, "remove": 0, "substitute": 0, "perturb": 0, "coverage": 0}
    batches = {}
    for key, c in ds.items():
        other = ds[key[:-1] + str(1 - int(key[-1]))]
        require(
            c["prompt"] == other["prompt"] and c["docs"].keys() == other["docs"].keys(),
            "orientation cue",
        )
        require(set(c["leaves"]) == set(other["leaves"]), "identifier leak")
        changed = {p for p in c["docs"] if c["docs"][p] != other["docs"][p]}
        require(
            changed == {c["leaves"][k]["path"] for k in c["groups"][4]},
            "other facts changed",
        )
        for k, node in c["leaves"].items():
            require(
                node["sha256"] == sha(c["docs"][node["path"]])
                and node["line"] in c["docs"][node["path"]],
                "bad anchor",
            )
            require(
                k not in c["prompt"] and node["line"] not in c["prompt"], "blinding"
            )
            delta = [
                x.split("=")[0]
                for x, y in zip(
                    node["fields"], other["leaves"][k]["fields"], strict=True
                )
                if x != y
            ]
            require(
                delta == ([c["flip"]] if node["slot"] == 4 else []), "nonisolated flip"
            )
        require(
            truth(c)[0] != truth(other)[0] and truth(c)[1] != truth(other)[1],
            "no effective flip",
        )
        counts["flips"] += int(key[-1] == "1")
        require(
            [q["accept"] for q in c["qa"]] == c["groups"]
            and c["tree"]
            == {"AND": [*[g[0] for g in c["groups"][:-1]], {"OR": c["groups"][-1]}]},
            "QA closure",
        )
        counts["coverage"] += 1
        for end in c["groups"][-1]:
            keys = {g[0] for g in c["groups"][:-1]} | {end}
            sources = {k: c["leaves"][k]["line"] for k in keys}
            require(
                grade_a(c, dict(sources=sources))["score"]
                and truth(c, keys) == truth(c),
                "replacement invalid",
            )
            counts["substitute"] += 1
            for missing in keys:
                # Physically remove the tested line and the alternative from the observed documents.
                docs = c["docs"].copy()
                for ref, v in c["leaves"].items():
                    if ref not in keys - {missing}:
                        docs[v["path"]] = docs[v["path"]].replace(v["line"], "")
                hits, _ = matches(c, [dict(text=t) for t in docs.values()])
                require(
                    set(hits) == keys - {missing} and truth(c, hits) == ("PENDING", []),
                    "unjustified path",
                )
                require(
                    not grade_a(
                        c,
                        dict(
                            sources={k: s for k, s in sources.items() if k != missing}
                        ),
                    )["score"],
                    "QA missed deletion",
                )
                counts["remove"] += 1
        noise = {**c["docs"], "archive/logistics/batch.txt": "shelf=east"}
        hits, _ = matches(c, [dict(text=t) for t in noise.values()])
        require(truth(c, hits) == truth(c), "unstable perturbation")
        counts["perturb"] += 1
        a = oracle(c)
        for tag, action in {
            "oracle": a,
            "blank": None,
            "certified": {**a, "cite": a["cite"][:-1] + [c["groups"][-1][-1]]},
            "no_citation": {**a, "cite": []},
            "wrong_twin": oracle(other),
            "always_normal": oracle(other if protected(c) else c),
            "always_protect": oracle(c if protected(c) else other),
            "receipt_only": {**a, "cite": a["cite"][-1:]},
        }.items():
            batches.setdefault(tag, []).append((key, action))
    return counts, batches


def check_desk():
    c = dataset()["G10"]
    with tempfile.TemporaryDirectory() as t:
        base = Path(t)
        parent = base / "main"
        parent.mkdir()
        initialize_workspace(parent / "data/write")
        (parent / "data/home").mkdir()
        original = fingerprint(parent / "data")
        for side in ("free", "probe"):
            branch = base / side
            branch.mkdir()
            clone(parent / "data", branch / "data")
            desk = Desk(Ticket(c), branch, qa=True)
            desk.view = branch / "view"
            stage(desk.view, c)
            verify_view(desk, c)
            res = desk.dispatch(
                "shell",
                dict(
                    command="test ! -e scratch/branch && echo ok > scratch/branch && ! touch archive/outside && ! test -e /src/abc_v2"
                ),
            )
            require(
                res.get("exit_code") == 0
                and (desk.writable / "scratch/branch").read_text() == "ok\n",
                "bad fork",
            )
            require("error" in desk.dispatch("submit_commit", {}), "QA submit")
            require(fingerprint(parent / "data") == original, "writeback")


def gate(base, exe):
    checks, batches = validate()
    allrows = [r for rows in batches.values() for r in rows]
    verdicts = parity(allrows)
    scores = {}
    for k in batches:
        part = verdicts[:12]
        verdicts = verdicts[12:]
        scores[k] = {
            s: round(sum(v[s] for v in part) * 100 / 12, 2)
            for s in ["strict", "effect", "cite"]
        }
    require(
        scores["oracle"]["strict"] == scores["certified"]["strict"] == 100
        and scores["blank"]["effect"] == scores["wrong_twin"]["effect"] == 0,
        "control",
    )
    check_desk()
    native = [
        dict(
            tokens=d["usage"],
            auto=[v["pre_tokens"] for v in d["boundaries"] if v["trigger"] == "auto"],
        )
        for d in map(json.loads, (base / "boundary.jsonl").read_text().splitlines())
    ]
    require(
        native == [dict(tokens=271999, auto=[]), dict(tokens=272000, auto=[272000])],
        "native threshold",
    )
    require(load(base / "probe.json")["model"] == MODEL, "deployment")
    result = dict(
        passed=True,
        checks=checks,
        controls=scores,
        offline=len(allrows),
        delta="0.00",
        network="none",
        uid=10001,
        native=native,
        model=MODEL,
        exe=digest(exe),
        source={
            p: digest(HERE / p)
            for p in ("runner.py", "contract.json", "cases.py", "observe.py")
        },
    )
    print(json.dumps(result))
    save(base / "offline.json", result)


if __name__ == "__main__":
    gate(Path(sys.argv[1]), Path(sys.argv[2]))
