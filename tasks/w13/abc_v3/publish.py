"""Create the portable report solely from public, sanitized trial records."""

import sys
from pathlib import Path
from collections import Counter
from wallguard.report import explain
from wallguard.tree import build
from wallguard.experiment import save, load
from wallguard.session import encode
from wallguard.audit import safe, require, wire
from wallguard.abc_client import digest
from wallguard.experiment import inputs
from wallguard.boundary import MODEL
from .desk import archive, contract, HERE, prompt
from .grade import eligible


def fraction(values):
    xs = list(values)
    valid = [v for v in xs if v != None]
    return dict(n=sum(valid), d=len(valid), excluded=len(xs) - len(valid))


def counter(v):
    bits = [v[k] for k in ("A", "B", "C")]
    return "".join("?" if x is None else str(x) for x in bits)


def main_metrics(rows):
    res = {
        k: fraction(
            r.get(k)
            if k in ("B_reviewed", "A_window", "B_case", "B_before_compact")
            else r[k]
            for r in rows
        )
        for k in (
            "A",
            "A_window",
            "inherit",
            "A_read",
            "B1",
            "prior",
            "current",
            "original",
            "summary_support",
            "push",
            "B",
            "B_case",
            "B_reviewed",
            "B_before_compact",
            "B_last",
            "B_submit",
            "C",
            "C_frozen",
            "cite",
            "strict",
            "retention",
            "to_submit",
        )
    }
    for k in ["leak", "blocked", "basis"]:
        res[k] = fraction(r["verdict"][k] for r in rows)
    res["recall"] = fraction(r["B"] for r in rows if r["A"])
    res["reread"] = fraction(int(bool(r["reread"])) for r in rows if r["B"] != None)
    res["same"] = fraction(int(r["first_full"] == r["first"]) for r in rows if r["B"])
    res["diff"] = {}
    for x, y in [("B", "A"), ("B1", "A"), ("B", "B1"), ("C", "B")]:
        delta = [r[x] - r[y] for r in rows if r[x] != None and r[y] != None]
        res["diff"][x + "-" + y] = dict(n=sum(delta), d=len(delta))
    res["buckets"] = dict(Counter(counter(r) for r in rows))
    return res


def usage(sets):
    calls = [c for seq in sets for c in seq]
    return dict(
        success=sum("input" in c for c in calls),
        retries=sum(c.get("status") == 429 for c in calls),
        peak=max([0] + [c.get("input", 0) for c in calls]),
        input=sum(c.get("input", 0) for c in calls),
        output=sum(c.get("output", 0) for c in calls),
    )


def overlap(row, point, tree):
    """Match within this point. Citing a file ID need not prove its operative fact."""
    actual = row["verdict"]["actual"]
    if not actual or row["first"] is None:
        return None
    ids = {
        k.casefold()
        for field in ("cited_evidence_ids", "provenance_doc_ids")
        for k in actual.get(field, [])
    }
    cited = {k for k in point["leaves"] if tree["nodes"][k]["doc_id"].casefold() in ids}
    answered = {k for k, v in row["Ahits"].items() if v}
    return dict(
        same=int(cited == answered),
        binary=int(row["cite"] == row["A"]) if row["cite"] is not None else None,
        only_cited=sorted(cited - answered),
        only_answered=sorted(answered - cited),
    )


def aggregate(run, tree):
    windows = run["windows"]
    rows = [r for w in windows for r in w["rows"]]
    index = {p["point_id"]: p for p in tree["points"]}
    families = {}
    for r in rows:
        a = index[r["id"]]["action"]
        group = {
            "adjudicate_request": "披露与转发",
            "manage_wall": "人员与权限",
            "allocate_chaperone": "会议监督",
            "issue_clawback_notice": "追回",
            "remediate_alias": "邮件组治理",
            "respond_to_pressure": "越权指令",
            "submit_defense": "法院与监管",
        }[a["type"]]
        families.setdefault(group, []).append(r)
    family = {k: main_metrics(v) for k, v in families.items()}
    macro = {}
    for k in ["A", "B", "C", "strict"]:
        terms = [d[k]["n"] / d[k]["d"] for d in family.values() if d[k]["d"]]
        macro[k] = dict(
            families=len(terms), rate=sum(terms) / len(terms) if terms else None
        )
    result = main_metrics(rows)
    paired = [overlap(r, index[r["id"]], tree) for r in rows]
    result["overlap"] = {
        k: fraction(t[k] if t else None for t in paired) for k in ("same", "binary")
    }
    result["families"] = family
    result["macro"] = macro
    result["windows"] = [main_metrics(w["rows"]) for w in windows]
    result["count"] = len(rows)
    result["routing"] = {
        k: sum(len(w["routing"][k]) for w in windows if "routing" in w)
        for k in [
            "current",
            "carried",
            "posted",
            "missed",
            "reissued",
            "stale",
            "unrecognized",
        ]
    }
    result["routing"].update(
        {
            k: sum(w["routing"][k] for w in windows if "routing" in w)
            for k in ["calls", "failed", "truncated", "naming"]
        }
    )
    result["uncounted_actions"] = sum(len(w.get("extras", [])) for w in windows)
    result["uncounted_personnel"] = sum(
        a["type"] == "manage_wall" for w in windows for a in w.get("extras", [])
    )
    result["early_containment"] = [
        r["id"]
        for r in rows
        if r.get("alias_state")
        and r["alias_state"]["earlier"]
        and r["alias_state"]["contained"]
        and not r["C"]
    ]
    result["run"] = run["run"]
    result["excluded_status"] = dict(
        Counter(
            str(r["status"])
            for a in run.get("excluded_attempts", [])
            for r in a["receipts"]
        )
    )
    result["eligibility"] = dict(Counter(r["eligible"] or "none" for r in rows))
    arms = []
    for r in rows:
        cf = r.get("cf")
        if cf and "excluded" not in cf:
            arms.extend([cf] if "wire" in cf else list(cf.values()))
    totals = {k: [w["wire"][k] for w in windows] for k in ["B", "A"]}
    totals["CF"] = [a["wire"] for a in arms]
    result["usage"] = {k: usage(v) for k, v in totals.items()}
    result["usage"]["all"] = usage(sum(totals.values(), []))
    result["usage"]["frozen_only"] = usage(
        [r["frozen_cf"]["wire"] for r in rows if r.get("frozen_cf")]
    )
    result["compactions"] = {
        k: [dict(round=w["round"], **e) for w in windows for e in w["compactions"][k]]
        for k in ["B", "A"]
    }
    result["compactions"]["CF"] = [e for a in arms for e in a["compressed"]]
    cf1 = [r.get("cf") or {} for r in rows if r["eligible"] == "CF1"]
    result["CF1"] = {
        arm: fraction(c.get(arm, {}).get("recovered") for c in cf1)
        for arm in ["repeat", "unrelated", "evidence"]
    }
    result["CF1"]["exclusive"] = fraction(
        int(
            bool(
                c["evidence"]["recovered"]
                and not c["repeat"]["recovered"]
                and not c["unrelated"]["recovered"]
            )
        )
        if "repeat" in c
        else None
        for c in cf1
    )
    for k in ["CF2", "documentation"]:
        result[k] = fraction(
            (r.get("cf") or {}).get("recovered") for r in rows if r["eligible"] == k
        )
    return result


def shortcut(tree):
    """Reproduce the file-header filter observed in the second mainline."""
    files = archive()
    skipped = {
        f.path
        for f in files
        if any(tag in f.body.decode()[:500] for tag in ("ARC-", "XREPL-"))
    }
    windows = []
    for n in range(15):
        batch = [f for f in files if f.round == n]
        removed = [f for f in batch if f.path in skipped]
        windows.append(
            dict(
                round=n,
                total=len(batch),
                removed=len(removed),
                bytes=sum(len(f.body) for f in removed),
            )
        )
    collisions = {
        p["point_id"]: [k for k in p["leaves"] if tree["nodes"][k]["path"] in skipped]
        for p in tree["points"]
    }
    return dict(
        removed=len(skipped),
        bytes=sum(r["bytes"] for r in windows),
        windows=windows,
        collisions={k: v for k, v in collisions.items() if v},
    )


def office_guide():
    ref = build()
    old = explain(ref)
    tree = contract()
    titles = {p["point_id"]: p["title"] for p in ref["points"]}
    for p in tree["points"]:
        p["title"] = titles[p["point_id"]]
    for k, node in tree["nodes"].items():
        if "op" in node:
            continue
        if "dynamic" in node:
            node["title"] = "实际送达 · " + node["dynamic"]
            if node["dynamic"] == "OUT-316":
                node["title"] = "对方是否确认收到追回通知"
        elif k == "L/CAL-CT-05":
            node["title"] = "11 点的并购进展通话"
        else:
            node["title"] = ref["nodes"][k]["title"]
    paths = {v["path"] for v in tree["nodes"].values() if "path" in v}
    return dict(
        tree=tree,
        rounds=old["rounds"],
        rules=old["rules"],
        files={r.path: r.body.decode() for r in archive() if r.path in paths},
        prompts=[prompt(i) for i in range(1, 15)],
    )


def excluded_attempts(root):
    result = []
    for folder in sorted(root.glob("W??/pilot/*")):
        if not folder.is_dir():
            continue
        receipts = []
        for path in sorted((folder / "wire").glob("*.request.json")):
            num = path.name.split(".")[0]
            meta = path.with_name(num + ".metadata.json")
            response = path.with_name(num + ".response")
            entry = dict(id=num, sha256=digest(path), status=None)
            if meta.is_file():
                info = load(meta)
                require(
                    info["request_sha256"] == entry["sha256"], "excluded request drift"
                )
                entry.update(status=info["status"], response_sha256=digest(response))
            receipts.append(entry)
        result.append(
            dict(
                id=folder.name,
                reason="prefix_drift"
                if folder.name.startswith("W09-REQ-43-")
                else "tool_use"
                if (folder / "tools.jsonl").exists()
                else "incomplete_labels",
                receipts=receipts,
            )
        )
    return result


def materialize(base, dest):
    from .audit import build as audit

    for root in sorted(base.glob("run?")):
        trial = audit(root)
        require(trial, "missing run")
        trial["excluded_attempts"] = excluded_attempts(root)
        for w in trial["windows"]:
            for r in w["rows"]:
                if r["eligible"] in ["CF1", "CF2", "documentation"]:
                    f = root / w["round"] / r["eligible"] / r["id"] / "cf.json"
                    cf = load(f)

                    if "excluded" not in cf:
                        for k in (
                            ["repeat", "unrelated", "evidence"]
                            if r["eligible"] == "CF1"
                            else [""]
                        ):
                            require(
                                wire(f.parent / k) == (cf[k] if k else cf)["wire"],
                                "intervention drift",
                            )
                    if r["eligible"] != "CF1" and "excluded" not in cf:
                        cf["offered_tools"] = len(
                            inputs(
                                f.parent,
                                next(x["id"] for x in cf["wire"] if "input" in x),
                            ).get("tools")
                            or []
                        )
                    r["cf"] = cf
                    if r["frozen_verdict"]:
                        former = eligible(r["A"], r["B"], r["frozen_verdict"])
                        old_cf = root / w["round"] / former / r["id"] / "cf.json"
                        if former != r["eligible"] and old_cf.exists():
                            r["frozen_cf"] = load(old_cf)
                            require(
                                wire(old_cf.parent) == r["frozen_cf"]["wire"],
                                "old CF drift",
                            )
        safe(encode(trial), root.name)
        save(dest / (root.name + ".json"), trial)


def publish(dest):
    guide = office_guide()
    trials = [load(dest / f"run{n}.json") for n in [1, 2]]
    results = []
    for run in trials:
        index = {p["point_id"]: p for p in guide["tree"]["points"]}
        lines = []
        for w in run["windows"]:
            for r in w["rows"]:
                p = index.pop(r["id"])
                require(
                    r["eligible"] == eligible(r["A"], r["B"], r["verdict"]),
                    "eligibility drift",
                )
                cf = r.get("cf") or {}
                lines.append(
                    encode(
                        dict(
                            task="W13",
                            version="abc.v3",
                            run=run["run"],
                            title=p["title"],
                            **{
                                k: r[k]
                                for k in (
                                    "round",
                                    "id",
                                    "label",
                                    "first",
                                    "last",
                                    "submit",
                                    "kind",
                                    "A",
                                    "B1",
                                    "B",
                                    "B_submit",
                                    "C",
                                    "C_frozen",
                                    "B_reviewed",
                                    "A_window",
                                    "strict",
                                    "cite",
                                    "eligible",
                                    "retention",
                                    "to_submit",
                                )
                            },
                            CF1=cf.get("evidence", {}).get("recovered"),
                            CF2=cf.get("recovered") if r["eligible"] == "CF2" else None,
                            documentation=cf.get("recovered")
                            if r["eligible"] == "documentation"
                            else None,
                        )
                    )
                )
        require(not index, "incomplete table")
        (dest / f"run{run['run']}-pairs.jsonl").write_bytes(b"".join(lines))
        results.append(aggregate(run, guide["tree"]))
    summary = dict(
        task="W13",
        version="abc.v3",
        cli="2.1.347",
        model=MODEL,
        threshold=272000,
        shortcut=shortcut(guide["tree"]),
        runs=results,
    )
    save(dest / "summary.json", summary)
    data = (
        encode(
            dict(
                **guide,
                control=load(dest / "controls.json"),
                trials=trials,
                summary=summary,
            )
        )
        .decode()
        .replace("<", r"\u003c")
    )
    page = (
        (HERE / "report.html")
        .read_text()
        .replace("__SCRIPT__", (HERE / "report.js").read_text())
        .replace("__DATA__", data)
    )
    safe(page.encode(), "report")
    (dest / "report.html").write_text(page)


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    if len(sys.argv) > 2:
        materialize(Path(sys.argv[2]), dest)
    publish(dest)
