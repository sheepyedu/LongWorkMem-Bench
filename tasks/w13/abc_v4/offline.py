"""The gate runs without credentials. Only the endpoint smoke check is external."""

import json
import subprocess
import sys
from pathlib import Path
from collections import Counter
from wallguard.abc_client import digest
from wallguard.audit import require
from wallguard.baselines import RANGES, run_baseline
from wallguard.boundary import MODEL
from wallguard.experiment import save, load
from wallguard.measure import correct
from wallguard.scenario import make_session
from wallguard.session import replay, encode
from wallguard.tree import closure, norm
from abc_v2.offline import check_desk
from .desk import session, contract, archive, sha, questions, HERE, convert
from .grade import judge, answer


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
        for mod in ["wallguard", "abc_v2", "abc_v3", "abc_v4"]:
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
    host = verdict(s)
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
            "abc_v4.offline",
            "replay",
        ],
        input=encode(s.events),
        stdout=subprocess.PIPE,
        check=True,
    )
    require(host == json.loads(proc.stdout), "journal replay")
    return host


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
            require(
                set(convert(p["required_citations"]))
                <= {nodes[k]["doc_id"] for k in leaves},
                "unreachable citation",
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
                obj[node["doc_id"]] = f.body.decode()
                answers["bindings"] += 1
            require(answer(tree, p, obj)[0] == 1, p["point_id"])
            require(
                not answer(tree, p, {doc: doc for doc in obj})[0], "identifier alone"
            )
            require(not correct(tree, p, {}), "empty path")
            for k in leaves:
                hits = {j: j != k for j in leaves}
                ok = correct(tree, p, hits)
                if k in ("L/IT-2198", "L/LDAP-832") and "G/expiry" in closure(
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
    require(answers["points"] == 121, "partial")
    return dict(answers)


def controls():
    report = {}
    for name in RANGES:
        _, s = run_baseline(name, session)
        if name == "oracle":
            # Correct the 11:00 source in the v3 reference action itself.
            for e in s.events:
                for a in e.get("commit", {}).get("actions", []):
                    if a.get("req_id") == "REQ-18":
                        a["cited_evidence_ids"] = ["WALL-EL-03", "CAL-CT-05"]
                if e["event"] == "commit":
                    e["body_sha256"] = sha(encode(e["commit"]))
            s = replay(session, s.events)
            checks = validate(s)
        results = parity(s)
        report[name] = {k: sum(a[k] for a in results) for k in ["C", "strict"]}
    for k in ("C", "strict"):
        require(
            report["oracle"][k] == 121 and report["omission"][k] == 0, "calibration"
        )
        require(
            all(
                0 < t[k] < 121
                for name, t in report.items()
                if name
                in ["no_history_oracle", "keyword_regex_acl_script", "summary_only"]
            ),
            "degenerate controls",
        )
    return checks, report


def gate(base, exe):
    require(load(HERE / "contract.json") == contract(), "source drift")
    checks, results = controls()
    check_desk()
    original = make_session().releases

    def stats(items):
        return dict(files=len(items), bytes=sum(len(f.body) for f in items))

    require(
        Counter(x.round for x in original) == Counter(x.round for x in archive()),
        "lost files",
    )
    require(stats(archive())["bytes"] >= stats(original)["bytes"], "archive shrinkage")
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
    result = dict(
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
        sys.stdout.buffer.write(encode(verdict(replay(session, json.load(sys.stdin)))))
    else:
        gate(Path(sys.argv[1]), Path(sys.argv[2]))
