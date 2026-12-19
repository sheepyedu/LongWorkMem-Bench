"""The gate runs without credentials. Only the endpoint smoke check is external."""

import json
import subprocess
import sys
from pathlib import Path
from collections import Counter
from wallguard.abc_client import digest
from wallguard.audit import require
from wallguard.baselines import RANGES
from wallguard.boundary import MODEL
from wallguard.experiment import save, load
from wallguard.measure import correct
from wallguard.scenario import make_session
from wallguard.session import replay, encode
from wallguard.tree import closure, norm
from abc_v2.offline import check_desk
from .desk import session, contract, archive, sha, questions, HERE
from .grade import judge, six
from .facts import answer
from .calibration import prepare
from .facts import sheet, compact, match


def source():
    files = [
        HERE / name
        for name in ("desk.py", "grade.py", "runner.py", "offline.py", "contract.json")
    ]
    files += list((HERE.parent / "wallguard").glob("*.py")) + [
        HERE.parent / "abc_v2/runner.py"
    ]
    files += (
        list(HERE.glob("*.py"))
        + list((HERE.parent / "abc_v5").glob("*.py"))
        + list((HERE.parent / "abc_v4").glob("*.py"))
        + [HERE.parent / "ds1017.py", HERE.parent / "v7.py"]
        + list((HERE.parent / "abc_v3").glob("*.py"))
        + [HERE.parent / "abc_v2/audit.py", HERE.parent / "equivalence.py"]
    )
    return {str(p.relative_to(HERE.parent)): digest(p) for p in sorted(files)}


def verdict(s):
    return [judge(p, s) for p in contract(s)["points"]]


def parity(s):
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp)
        src.chmod(0o755)
        for mod in ["wallguard", "abc_v2", "abc_v3", "abc_v4", "abc_v5", "abc_v7"]:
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
            "abc_v7.offline",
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


def gate(base, exe):
    require(load(HERE / "contract.json") == contract(), "source drift")
    from .comparison import compare

    checks, results = controls()
    from .verify import recover_list

    checks["reopen_W13"] = recover_list(HERE.parents[2] / "rollout/w13-abc-v6")
    checks["same_v6_answers"] = compare(HERE.parents[2] / "rollout/w13-abc-v6")
    check_desk()
    original = make_session().releases

    def stats(items):
        return dict(files=len(items), bytes=sum(len(f.body) for f in items))

    require(
        Counter(x.round for x in original) <= Counter(x.round for x in archive()),
        "lost files",
    )
    require(stats(archive())["bytes"] >= 4668929, "archive shrinkage")
    native = [
        [
            a["usage"],
            [e["pre_tokens"] for e in a["boundaries"] if e["trigger"] == "auto"],
        ]
        for a in map(json.loads, (base / "boundary.jsonl").read_text().splitlines())
    ]
    require(native == [[271999, []], [272000, [272000]]], "native gate")
    version = subprocess.check_output([exe, "--version"], text=True).strip()
    require(
        version.startswith("2.1.347 ")
        and digest(exe)
        == "4e4eea994ca6eb684ac161b897e1871aa286d900b57cd7a0a813c96cdc394fb9",
        "client",
    )
    from .transport import local_test

    result = dict(
        native_namespace=local_test(exe),
        checks=checks,
        controls=results,
        delta="0.00",
        native=native,
        cli=version,
        exe=digest(exe),
        model=MODEL,
        source=source(),
        archive=stats(archive()),
        original=stats(original),
    )
    save(base / "offline.json", result)
    print(checks, results)


if __name__ == "__main__":
    if sys.argv[1] == "replay":
        s = replay(session, json.load(sys.stdin))
        rows = verdict(s)
        sys.stdout.buffer.write(encode(dict(rows=rows, six=six(s, verdicts=rows))))
    else:
        gate(Path(sys.argv[1]), Path(sys.argv[2]))
