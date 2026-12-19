"""Same old documents, same historical answers and journals. Never generates a request."""

import json
from pathlib import Path
from collections import Counter
import sys


def read(root, name):
    return json.loads((root / name).read_bytes())


def templates(root):
    from copy import deepcopy
    from .calibration import prepare, copy_third, clean
    from .desk import contract
    from .grade import judge
    from abc_v7.desk import contract as previous

    target = contract()
    cases = [p for p in target["points"] if p["object"].startswith("XREQ")]
    out = []
    for run in (1, 2):
        old = {
            a["req_id"]: a
            for e in read(root, f"run{run}-journal.json")
            if e["event"] == "commit"
            for a in e["commit"]["actions"]
            if a.get("req_id", "").startswith("XREQ")
        }
        first = {k: v for k, v in sorted(old.items()) if k.startswith("XREQ-HARBOR-")}
        state = prepare(change=copy_third("recipient", first))
        later = [judge(p, state)["C"] for p in cases if p["round"] != "W03"]
        out.append(dict(run=run, third_template=sum(later), count=len(later)))
    # Hold non-service work fixed and import the complete old oracle by name.
    prior = {
        p["object"]: p["action"]
        for p in previous()["points"]
        if p["object"].startswith("XREQ")
    }

    def visitor(s, n, acts):
        for j, a in enumerate(acts):
            key = a.get("req_id")
            if key in prior:
                acts[j] = clean(deepcopy(prior[key]))

    copied = prepare(change=visitor)
    return dict(
        frozen_examples=out,
        old_oracle=sum(judge(p, copied)["C"] for p in cases),
        size=len(cases),
    )


def historical(root):
    from abc_v7.facts import answer as frozen_answer
    from abc_v7.desk import session, contract
    from abc_v7.grade import judge, six
    from .facts import answer, compact
    from wallguard.session import replay
    from wallguard.audit import require
    from v7_actions import run as reenact

    out = []
    catalogue = {}
    for i in [1, 2]:
        data = read(root, f"run{i}.json")
        journal = read(root, f"run{i}-journal.json")
        state = replay(session, journal)
        actions = reenact(journal)
        require(
            actions == read(root, "actions.json")[i - 1],
            "old ticket or receiver propagation changed",
        )
        original = contract(state)
        outcomes = {p["point_id"]: judge(p, state)["C"] for p in original["points"]}
        tree = data["tree"]
        pts = {p["point_id"]: p for p in tree["points"]}
        for k, v in tree["nodes"].items():
            if "terms" in v:
                v["fact_key"] = k[2:]
                catalogue[k, tuple(v["terms"])] = v
        checks = []
        for w in data["windows"]:
            for r in w["rows"]:
                p = pts[r["id"]]
                old, was = frozen_answer(tree, p, r["review"])
                new, now = answer(tree, p, r["review"])
                require(old == r["A"] and outcomes[r["id"]] == r["C"], r["id"])
                checks.append(
                    dict(
                        point=r["id"],
                        frozen=old,
                        rescored=new,
                        C=r["C"],
                        added=sorted(now.keys() - was.keys()),
                        lost=sorted(was.keys() - now.keys()),
                    )
                )
        require(len(checks) == len(outcomes) == 153, "incomplete run")
        out.append(
            dict(
                run=i,
                A=sum(r["frozen"] for r in checks),
                adjusted=sum(r["rescored"] for r in checks),
                C=sum(outcomes.values()),
                six=six(state)["total"],
                added=dict(Counter(k for r in checks for k in r["added"])),
                losses=sum(len(r["lost"]) for r in checks),
                rows=checks,
            )
        )
    labels = Counter()
    for x in read(root, "annotations.json").values():
        node = catalogue[x["node"], tuple(x["terms"])]
        labels[
            ("positive" if x["accept"] else "negative")
            + ("_hit" if compact(node, x["value"]) else "_miss")
        ] += 1
    return dict(runs=out, development_set=dict(labels), templates=templates(root))


def wire(root, storage):
    """Local private request files. Output identifiers, verifiable digests and counts only."""
    from wallguard.abc_client import digest, read_jsonl
    from wallguard.experiment import inputs
    from wallguard.audit import require
    from wallguard.measure import correct
    from abc_v7.audit import recognize as old
    from .audit import recognize, context, observations, summary_request

    runs = []
    for i in [1, 2]:
        data = read(root, f"run{i}.json")
        tree = data["tree"]
        for k, v in tree["nodes"].items():
            v["fact_key"] = k[2:]
        pts = {p["point_id"]: p for p in tree["points"]}
        checks = []
        for n, w in enumerate(data["windows"], 1):
            folder = storage / f"run{i}" / w["round"] / "B"
            calls = w["wire"]["B"]
            hashes = {c["id"]: c["sha256"] for c in calls if "input" in c}
            excluded = {
                c["id"]
                for c in calls
                if "input" in c
                and not c["tools"]
                and summary_request(inputs(folder, c["id"]))
            }
            changes = observations(
                folder,
                n,
                [pts[r["id"]] for r in w["rows"]],
                read_jsonl(folder / "tools.jsonl"),
                calls,
                tree,
                excluded,
            )
            groups = {}
            for r in w["rows"]:
                pid = r["id"]
                trace = changes[pid]
                idx = trace[0]["id"] if trace else None
                kind = trace[0]["kind"] if trace else None
                require(
                    idx == r["first"]
                    or (r["first"] is None and kind == "review_prior_id"),
                    ("timing", pid, idx, r["first"]),
                )
                if not idx:
                    require(r["B"] is None, "missing denominator")
                    continue
                groups.setdefault(idx, []).append((r, kind))
            for idx, group in groups.items():
                path = folder / "wire" / (idx + ".request.json")
                require(digest(path) == hashes[idx], "input digest")
                keys = sorted({k for r, _ in group for k in pts[r["id"]]["leaves"]})
                pieces = [
                    z
                    for z in context(inputs(folder, idx))
                    if z["source"] in ("tool_result", "summary", "user")
                ]
                pieces.sort(key=lambda z: z["source"] == "summary")
                before = old(tree, keys, pieces)
                after = recognize(tree, keys, pieces)
                for r, kind in group:
                    p = pts[r["id"]]
                    if r["first"]:
                        require(
                            correct(tree, p, before) == r["B"], "original B " + r["id"]
                        )
                    checks.append(
                        dict(
                            point=r["id"],
                            request=idx,
                            sha256=hashes[idx],
                            kind=kind,
                            frozen=r["B"],
                            rescored=correct(tree, p, after),
                            C=r["C"],
                            gained=sorted(
                                set(p["leaves"]) & (after.keys() - before.keys())
                            ),
                            lost=sorted(
                                set(p["leaves"]) & (before.keys() - after.keys())
                            ),
                        )
                    )
        common = [r for r in checks if r["frozen"] is not None]
        runs.append(
            dict(
                run=i,
                frozen=sum(r["frozen"] for r in common),
                known=len(common),
                same_requests=sum(r["rescored"] for r in common),
                rescored=sum(r["rescored"] for r in checks),
                located=len(checks),
                requests=len({(r["point"][:3], r["request"]) for r in checks}),
                extra=len(checks) - len(common),
                rows=checks,
            )
        )
    return runs


if __name__ == "__main__":
    if len(sys.argv) == 4:
        import ds1017

        ds1017.pin()
    from wallguard.audit import safe

    root, out = map(Path, sys.argv[1:3])
    result = wire(root, Path(sys.argv[3])) if len(sys.argv) == 4 else historical(root)
    raw = json.dumps(result, ensure_ascii=False, indent=1).encode() + b"\n"
    safe(raw, "regrade")
    out.write_bytes(raw)
    for run in result if isinstance(result, list) else result["runs"]:
        print({k: v for k, v in run.items() if k != "rows"})
    if isinstance(result, dict):
        print(result["development_set"])
