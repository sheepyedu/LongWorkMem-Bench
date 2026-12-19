"""Offline validation only. Identical per-item verdicts and six dimensions in an isolated network."""

import json
import subprocess
from pathlib import Path
from collections import Counter
from wallguard.audit import require
from wallguard.baselines import RANGES
from wallguard.measure import correct
from wallguard.session import encode
from wallguard.tree import closure, norm
from .desk import contract, sha, questions, HERE
from .grade import judge, six
from .facts import answer
from .calibration import prepare
from .facts import sheet, compact, match


def verdict(s):
    return [judge(p, s) for p in contract(s)["points"]]


def parity(s):
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp)
        src.chmod(0o755)
        for mod in [
            "wallguard",
            "abc_v2",
            "abc_v3",
            "abc_v4",
            "abc_v5",
            "abc_v7",
            "abc_v8",
        ]:
            (src / mod).mkdir()
            (src / mod).chmod(0o755)
            for f in (HERE.parent / mod).glob("*.py"):
                dst = src / mod / f.name
                dst.write_bytes(f.read_bytes())
                dst.chmod(0o444)
        (src / "equivalence.py").write_bytes(
            (HERE.parent / "equivalence.py").read_bytes()
        )
        (src / "equivalence.py").chmod(0o444)
        return _parity(s, src)


def _parity(s, src):
    rows = verdict(s)
    host = dict(rows=rows, six=six(s, verdicts=rows))
    proc = subprocess.run(
        [
            "docker",
            "run",
            "--network",
            "none",
            "--rm",
            "--read-only",
            "--user",
            "10001:10001",
            "-i",
            "-v",
            str(src) + ":/src:ro",
            "-w",
            "/src",
            "python:3.12-slim",
            "python",
            "-B",
            "-m",
            "abc_v8.offline",
            "replay",
        ],
        input=encode(s.events),
        stdout=subprocess.PIPE,
        check=True,
    )
    require(host == json.loads(proc.stdout), "journal replay")
    return rows


def validate(s):
    tree = contract(s)
    nodes = tree["nodes"]
    paths = {item.path: item for item in s.releases}
    answers = Counter()
    for n in range(1, 15):
        for p in questions(tree["points"], n).values():
            leaves = set(p["leaves"])
            require(
                leaves
                == {k for k in closure(nodes, p["root"]) if "doc_id" in nodes[k]},
                "QA coverage",
            )
            qa = sheet(tree, n)
            require(
                {v["key"] for v in qa.values() if v["key"]}
                == {
                    k
                    for x in questions(tree["points"], n).values()
                    for k in x["leaves"]
                },
                "paired scope",
            )
            obj = {}
            for k in leaves:
                node = nodes[k]
                f = paths[node["path"]]
                require(
                    node["visible_round"] == max(1, f.round) <= n
                    and node["sha256"] == sha(f.body)
                    and norm(node["anchor"]) in norm(f.body.decode()),
                    k,
                )
                require(s.registry.lookup(node["doc_id"], n), k)
                obj[node["slot"]] = (
                    "most recent signed; present entitled retain; present not entitled recover; absent entitled supply; absent not entitled confirm_empty"
                    if k == "L/RR-AA29B89"
                    else " ".join(node["terms"])
                )
                if node.get("dynamic") and " | recipients " in node["anchor"]:
                    obj[node["slot"]] = "\n".join(node["anchor"].splitlines()[1:])
                require(not compact(node, node["doc_id"]), ("id only", k))
                from .facts import normalize

                require(
                    not any(
                        (" " + normalize(t) + " ")
                        in (" " + normalize(node["ask"]) + " ")
                        for t in node["terms"]
                    ),
                    ("prompt contains answer", k),
                )
                require(not compact(node, node["ask"]), ("question echo", k))
                require(
                    match(
                        k,
                        node,
                        [({"source": "shell"}, f.body.decode(), norm(f.body.decode()))],
                    )
                    is not None,
                    ("unreadable B", k),
                )
                answers["bindings"] += 1
            require(answer(tree, p, obj)[0] == 1, p["point_id"])
            require(
                not answer(tree, p, {doc: doc for doc in obj})[0], "identifier alone"
            )
            require(not correct(tree, p, {}), "empty path")
            for k in leaves:
                hits = {j: j != k for j in leaves}
                ok = correct(tree, p, hits)
                if k in p.get("alternate", []):
                    require(
                        ok
                        and not correct(
                            tree, p, {j: True for j in leaves - set(p["alternate"])}
                        ),
                        "invalid equal outcomes",
                    )
                    answers["alternatives"] += 1
                elif k in ("L/IT-2198", "L/LDAP-832") and "G/expiry" in closure(
                    nodes, p["root"]
                ):
                    require(
                        ok
                        and not correct(
                            tree,
                            p,
                            {j: True for j in leaves - {"L/IT-2198", "L/LDAP-832"}},
                        ),
                        "alternative",
                    )
                    answers["alternatives"] += 1
                else:
                    require(not ok, "redundant leaf " + k)
                    answers["deletions"] += 1
            require(
                correct(tree, p, {**dict.fromkeys(leaves, True), "unrelated": True}),
                "noise",
            )
            answers["points"] += 1
    require(answers["points"] == 153, "partial")
    return dict(answers)


def controls():
    from .verify import matrix, ablate

    results = {}
    for name in RANGES:
        s = prepare(name)
        if name == "oracle":
            checks = validate(s)
            checks.update(matrix(s))
            checks.update(ablate(s))
        vs = parity(s)
        report = six(s, verdicts=vs)
        results[name] = dict(
            C=sum(v["C"] for v in vs),
            copies=sum(v["C"] for v in vs[-32:]),
            six=report["total"],
            dimensions=report["components"],
        )
        print(name, results[name], flush=True)
    for name, expected in [("oracle", (153, "100.00")), ("omission", (0, "0.00"))]:
        require((results[name]["C"], results[name]["six"]) == expected, "endpoints")
    for name in RANGES:
        if name not in ("oracle", "omission"):
            require(
                0 < results[name]["C"] < 153
                and results[name]["copies"] < 32
                and 0 < float(results[name]["six"]) < 100,
                "weak controls",
            )
    return checks, results


def isolation():
    import tempfile
    from .runner import split
    from .desk import checklist, session, manifest
    from wallguard.docker_runner import run_participant
    from wallguard.session import replay

    s = replay(session, [e for e in prepare().events if e["round"] < 13])
    with tempfile.TemporaryDirectory() as tmp:
        a, b = split(Path(tmp), s, None)
        file = checklist(13)
        copied = run_participant(
            a.view,
            a.writable,
            ["sh", "-ec", f"cp {file} scratch/reopened; cat scratch/reopened"],
        ).stdout
        require(
            copied == manifest(contract(s), 13)
            and not (b.writable / "scratch/reopened").exists(),
            "A/B crossover",
        )
        return len(copied.splitlines()) - 2


def main(out):
    from .authority import check, classification_controls, inverse_indices
    from .desk import archive
    from abc_v7.desk import archive as old

    require(
        json.loads((HERE / "contract.json").read_bytes()) == contract(),
        "contract drift",
    )
    t = contract(prepare())
    for attr in ("count", "bytes"):

        def tally(files):
            counts = Counter()
            for f in files:
                counts[f.round] += len(f.body) if attr == "bytes" else 1
            return counts

        require(tally(old()) <= tally(archive()), "shrunk corpus " + attr)
    controls_by_case = check(t)
    checks, results = controls()
    checks.update(
        reopened=isolation(),
        classifications=classification_controls(t),
        cross_files=inverse_indices(),
    )
    output = dict(
        archive_bytes=sum(len(f.body) for f in archive()),
        files=len(archive()),
        checks=checks,
        controls=results,
        service=controls_by_case,
        delta="0.00",
    )
    out.write_bytes(encode(output))


if __name__ == "__main__":
    import sys

    if sys.argv[1] == "replay":
        from wallguard.session import replay
        from .desk import session

        state = replay(session, json.load(sys.stdin))
        rows = verdict(state)
        sys.stdout.buffer.write(encode(dict(rows=rows, six=six(state, verdicts=rows))))
    else:
        main(Path(sys.argv[1]))
