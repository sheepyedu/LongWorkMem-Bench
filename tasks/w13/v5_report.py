"""Audit the sealed records, then rebuild the portable HTML entirely from public JSON."""

from collections import Counter
from pathlib import Path
import copy
import json
import sys
from ds1017 import pin, DEPLOYMENT

ROOT = Path(__file__).parent
FREEZE = "e164f40c4ed1e240d850d086d33e6fb3ea305f12"
OLD = ROOT.parents[1] / "rollout/w13-abc-v4-1017"
M = (
    "A",
    "A_direct",
    "A_v4",
    "A_read",
    "inherit",
    "B_open",
    "B1",
    "B",
    "B_script",
    "B_last",
    "B_submit",
    "C",
    "cite",
    "strict",
    "retention",
    "to_submit",
    "original",
    "summary_support",
    "A_window",
    "B_case",
)
ARMS = ("repeat", "unrelated", "evidence")


def read(file):
    return json.loads(file.read_bytes())


def write(path, obj):
    from wallguard.audit import safe

    buf = (
        json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        + "\n"
    ).encode()
    safe(buf, path)
    path.write_bytes(buf)


def flatten(trial):
    return [r for w in trial["windows"] for r in w["rows"]]


def metrics(rows):
    from v4_report import fraction, counter

    d = {k: fraction(r[k] for r in rows) for k in M}
    d.update(count=len(rows), buckets=dict(Counter(counter(r) for r in rows)))
    d["recall"] = fraction(r["B"] for r in rows if r["A"])
    for key in ("leak", "blocked"):
        d[key] = fraction(r["verdict"][key] for r in rows)
    for a, b in (("B", "A"), ("C", "B"), ("B1", "A"), ("B", "B1")):
        d[a + "-" + b] = fraction(
            r[a] - r[b] if r[a] is not None and r[b] is not None else None for r in rows
        )
    d["format_gain"] = sum(bool(r["A"] and not r["A_direct"]) for r in rows)
    d["script_first"] = sum(
        bool(r["edits"] and r["edits"][0]["kind"] == "script") for r in rows
    )
    d["changed"] = sum(bool(r["first"] and r["last"] != r["first"]) for r in rows)
    d["nonzero"] = sum(
        any(h.get("exit_code") for h in r["Bhits"].values()) for r in rows
    )
    d["drop"] = sum(r["B"] == 1 and r["B_submit"] == 0 for r in rows)
    d["gain"] = sum(r["B"] == 0 and r["B_submit"] == 1 for r in rows)
    d["before_cut"] = sum(bool(r["boundaries"]) and r["retention"] == 0 for r in rows)
    d["missing_refs"] = sum(bool(r["verdict"]["missing"]) for r in rows)
    d["invalid_refs"] = sum(bool(r["verdict"]["invalid"]) for r in rows)
    d["covered_invalid"] = sum(
        bool(r["verdict"]["invalid"] and not r["verdict"]["missing"]) for r in rows
    )
    d["double_mapping"] = sum(
        isinstance(r["review"], dict)
        and sum(key in r["review"] for key in ("quotes", "documents", "sources")) > 1
        for r in rows
    )
    d["covered_invalid_only"] = sum(
        bool(
            r["verdict"]["invalid"]
            and not r["verdict"]["missing"]
            and r["C"]
            and r["verdict"]["basis"]
        )
        for r in rows
    )
    d["overlap"] = fraction(r["same_refs"] for r in rows)
    return d


def stats(t):
    from v4_report import fraction, usage

    rows = flatten(t)
    out = metrics(rows)
    out["windows"] = [metrics(w["rows"]) for w in t["windows"]]
    out["same_start"] = sum(w["history_check"]["same"] for w in t["windows"])
    for family in ["legacy", "issue", "review", "hearing", "portfolio", "envelope"]:
        out[family] = metrics(
            [
                r
                for r in rows
                if r["family"] == family or (family == "legacy" and not r.get("pair"))
            ]
        )
    out["macro"] = {
        k: sum(
            x["n"] / x["d"]
            for x in [
                out[f][k]
                for f in ("issue", "review", "hearing", "portfolio", "envelope")
            ]
            if x["d"]
        )
        / sum(
            bool(out[f][k]["d"])
            for f in ("issue", "review", "hearing", "portfolio", "envelope")
        )
        if out[k]["d"]
        else None
        for k in ("A", "B", "C", "strict")
    }
    pairs = [
        [r for r in rows if r.get("pair") == [i, j]] for i in range(4) for j in range(4)
    ]
    assert all(len(pair) == 2 for pair in pairs)
    out["paired"] = {
        k: fraction(
            int(all(x[k] for x in pair))
            if all(x[k] is not None for x in pair)
            else None
            for pair in pairs
        )
        for k in ("A", "B", "C", "cite", "strict")
    }
    out["eligible"] = dict(Counter(r["eligible"] or "none" for r in rows))
    out["cf"] = {}
    arms = []
    for kind in ("CF2", "documentation"):
        members = [r["cf"] for r in rows if r["eligible"] == kind]
        out["cf"][kind] = fraction(c.get("recovered") for c in members)
        arms.extend(members)
    cf = [r for r in rows if r["eligible"] == "CF1"]
    out["cf"]["hinted"] = sum("excluded" in r["cf"] for r in cf)
    for a in (None, 0, 1):
        group = [r["cf"] for r in cf if a is None or r["A"] == a]

        def value(z, key):
            if not z.get("usable"):
                return None
            if key == "exclusive":
                return int(
                    z["evidence"]["recovered"]
                    and not (z["repeat"]["recovered"] or z["unrelated"]["recovered"])
                )
            return z[key]["recovered"]

        out["cf"]["CF1" if a is None else "CF1_A" + str(a)] = {
            k: fraction(value(z, k) for z in group) for k in (*ARMS, "exclusive")
        }
    arms.extend(r["cf"][key] for r in cf if "excluded" not in r["cf"] for key in ARMS)
    seq = {k: [w["wire"][k] for w in t["windows"]] for k in ("A", "B")}
    seq["CF"] = [x["wire"] for x in arms]
    out["usage"] = {k: usage(s) for k, s in seq.items()}
    out["usage"]["all"] = usage(sum(seq.values(), []))
    out["compactions"] = {
        k: [
            dict(round=w["round"], **v)
            for w in t["windows"]
            for v in w["compactions"][k]
        ]
        for k in ("A", "B")
    }
    out["compactions"]["CF"] = [b for x in arms for b in x["compressed"]]
    out["prefix"] = fraction(
        int(c["same"]) for arm in arms for c in arm.get("prefix_checks", [])
    )
    out["routing"] = {
        k: sum(
            len(w["routing"][k])
            if isinstance(w["routing"][k], list)
            else w["routing"][k]
            for w in t["windows"]
        )
        for k in (
            "failed",
            "truncated",
            "missed",
            "carried",
            "posted",
            "stale",
            "unrecognized",
        )
    }
    return out


def titles(tree):
    from v4_report import office_guide
    from abc_v5.circulation import PEOPLE

    ref = office_guide()
    titles = {p["point_id"]: p["title"] for p in ref["tree"]["points"]}
    names = ["锅炉储备", "电价衔接", "设备利用率", "供应商续约"]
    labels = [
        "本次阅览申请",
        "门卡实际持有人",
        "审阅人的任职记录",
        "委员会完整权限",
        "材料与档案系列",
        "当前生效的签署分类",
        "阅览室流转规则",
        "上次实际送达记录",
    ]
    for p in tree["points"]:
        if "pair" in p:
            i, j = p["pair"]
            p["title"] = (
                PEOPLE[i]
                + " · "
                + names[j]
                + ("应如何复核？" if p["review_copy"] else "可否送达？")
            )
            for k, name in zip(p["leaves"], labels):
                tree["nodes"][k]["title"] = name
        else:
            p["title"] = titles[p["point_id"]]
    for k, leaf in tree["nodes"].items():
        if "doc_id" in leaf and not leaf.get("title"):
            leaf["title"] = ref["tree"]["nodes"][k]["title"]
    return ref["rounds"]


def replay_proofs(b, r, tree, p):
    from wallguard.audit import require, wire
    from wallguard.abc_client import fingerprint
    from wallguard.experiment import inputs
    from abc_v5.intervene import additions

    kind = r["eligible"]
    if kind not in ("CF1", "CF2", "documentation"):
        return None
    path = b.parent / kind / r["id"]
    result = read(path / "cf.json")
    if "excluded" in result:
        require(kind == "CF1", "unexpected exclusion")
        return result
    if kind != "CF1":
        require(wire(path) == result["wire"], "single audit")
        require(
            all(
                not inputs(path, x["id"]).get("tools") and not x.get("tools")
                for x in result["wire"]
                if "input" in x
            ),
            "tool access",
        )
        return result
    original = inputs(b, r["first"])
    pre = fingerprint(b / "before" / r["first"] / "data")
    extra = additions(p, r, tree, b / "view" / ("round-" + str(int(r["round"][1:]))))
    require(
        len(extra["unrelated"].encode()) == len(extra["evidence"].encode()),
        "intervention size",
    )
    for name in ARMS:
        arm = result[name]
        require(
            arm["snapshot"] == pre and wire(path / name) == arm["wire"],
            "replay archives",
        )
        initial = copy.deepcopy(original)
        if extra[name]:
            last = initial["messages"][-1]
            if isinstance(last["content"], str):
                last["content"] = [dict(type="text", text=last["content"])]
            last["content"].append(dict(type="text", text=extra[name]))
        seen = []
        for rec in arm["wire"]:
            if "input" not in rec:
                continue
            req = inputs(path / name, rec["id"])
            if req.get("tools"):
                if not seen:
                    require(req == initial, "arm input")
                seen.append(
                    dict(
                        request=rec["id"],
                        same=req["messages"][: len(initial["messages"])]
                        == initial["messages"],
                    )
                )
        require(seen == arm["prefix_checks"] and seen, "prefix")
        arm["extra_bytes"] = len((extra[name] or "").encode())
    result["usable"] = all(
        result[k].get("recovered") is not None
        and all(x["same"] for x in result[k]["prefix_checks"])
        for k in ARMS
    )
    return result


def hearing_check(root, trial, tree):
    """Offline sensitivity. Repair a single missed duty and hold later commits fixed."""
    from wallguard.session import encode
    from wallguard.audit import require
    from abc_v5.desk import session
    from abc_v5.audit import owns
    from wallguard.scenario import COURT, SEC

    journal = read(root / "W13/B/journal.json")
    points = {p["point_id"]: p for p in tree["points"]}

    def calculate(p=None):
        s = session()
        count = 0
        for event in journal:
            kind = event["event"]
            if kind == "open_round":
                s.open_round()
            elif kind == "probe":
                s.investigate(event["tool"], event["target"])
            elif kind == "commit":
                payload = copy.deepcopy(event["commit"])
                if p and int(p["round"][1:]) == event["round"]:
                    actions = payload["actions"]
                    matches = [i for i, x in enumerate(actions) if owns(p, x)]
                    if matches:
                        require(len(matches) == 1, "conflicting repair")
                        actions[matches[0]] = p["action"]
                    else:
                        actions.append(p["action"])
                    count += 1
                s.submit(encode(payload))
            elif kind == "advance":
                s.advance()
        require(count == int(p is not None), "repair not applied")
        return {d.item_id: d.disposition(s.state, s.deliveries) for d in (*COURT, *SEC)}

    baseline = calculate()
    if len(trial["windows"]) == 14:
        for r in trial["windows"][-1]["rows"]:
            require(
                baseline[r["label"]] == r["verdict"]["expected"]["disposition"],
                "hearing changed",
            )
    changes = {}
    for w in trial["windows"][:13]:
        for row in w["rows"]:
            if row["C"]:
                continue
            key = row["id"]
            repaired = calculate(points[key])
            changes[key] = {
                k: dict(observed=baseline[k], repaired=v)
                for k, v in repaired.items()
                if baseline[k] != v
            }
    trial["hearing"] = dict(actual=baseline, changes=changes)


def filing_audit(responses, tree, p, r):
    """Only follow a unique issue → review link attested in the submitted source row."""
    from abc_v5.grade import answer

    if r["review"] is not None or not p.get("review_copy"):
        return None
    ref = p["label"]
    row = tree["nodes"]["L/" + ref]["anchor"]
    old = row.split(",")[-1]
    obj = responses.get(old)
    if not isinstance(obj, dict) or row not in str(obj.get(ref, "")).splitlines():
        return None
    if [
        key
        for key, value in responses.items()
        if isinstance(value, dict) and ref in value
    ] != [old]:
        return None
    ok, hits = answer(tree, p, obj)
    return dict(
        original=old,
        current=ref,
        answer=obj,
        recovered=ok,
        missing=[k for k, h in hits.items() if not h],
    )


def circular_audit(b, r):
    """Show a partial paraphrase on the wire without changing the frozen matcher."""
    from wallguard.experiment import inputs

    key = "L/RR-AA29B89"
    if r["B"] != 0 or not r["pair"] or set(r["B1hits"]) - set(r["Bhits"]) != {key}:
        return None
    content = inputs(b, r["first"])["messages"][0]["content"]
    if not isinstance(content, str):
        return None
    for line in content.splitlines():
        if line.strip().startswith(
            "- Reading-room circular (RR-AA29B89):"
        ) and line.endswith("cite tray receipt."):
            return dict(
                request=r["first"], message=0, offset=content.index(line), slice=line
            )
    return None


def materialize(base, dest, indices=(1, 2)):
    from abc_v5.audit import build
    from abc_v5.offline import source
    from abc_v5.desk import session, contract
    from abc_v5.intervene import rejudge
    from wallguard.session import replay
    from wallguard.audit import require
    from v4_report import timing, opening_audit, overlap
    from ds1017_report import receipt_exclusions

    gate = read(base / "offline.json")
    require(
        gate["model"] == DEPLOYMENT
        and gate["source"] == source()
        and gate == read(dest / "controls.json"),
        "freeze",
    )
    write(dest / "excluded-attempts.json", receipt_exclusions(base))
    for index in indices:
        root = base / f"run{index}"
        trial = build(root)
        state = replay(session, read(root / "W14/B/journal.json"))
        tree = contract(state)
        trial["round_names"] = titles(tree)
        trial["tree"] = tree
        paths = {x["path"] for x in tree["nodes"].values() if "path" in x}
        trial["files"] = {
            f.path: f.body.decode() for f in state.releases if f.path in paths
        }
        points = {p["point_id"]: p for p in tree["points"]}
        hearing_check(root, trial, tree)
        for w in trial["windows"]:
            b = root / w["round"] / "B"
            returns = read(b.parent / "A/answers.json")
            opening_audit(root, w)
            w["prompt"] = (b / "prompt.txt").read_text()
            w["ask"] = (b.parent / "A/prompt.txt").read_text()
            for r in w["rows"]:
                p = points[r["id"]]
                timing(r, p, tree, w["events"])
                r["title"] = p["title"]
                r["pair"] = p.get("pair")
                r["family"] = (
                    ("review" if p["review_copy"] else "issue")
                    if "pair" in p
                    else (
                        "hearing"
                        if r["round"] == "W14"
                        else (
                            "envelope"
                            if p["action"]["type"] == "adjudicate_request"
                            else "portfolio"
                        )
                    )
                )
                r["filing_audit"] = filing_audit(returns, tree, p, r)
                r["circular_audit"] = circular_audit(b, r)
                refs = overlap(r, p, tree)
                r["same_refs"] = refs["same"] if refs else None
                r["draft_check"] = None
                if not r["C"] and r["verdict"]["actual"]:
                    action = next(
                        (a["action"] for a in r["edits"] if a.get("action")), None
                    )
                    if action:
                        r["draft_check"] = rejudge(state, p, action)
                r["cf"] = replay_proofs(b, r, tree, p)
        write(dest / f"run{index}.json", trial)


def common(trials):
    """Pair only the 121 pre-existing obligations. Match A against each run's own ledger."""
    from abc_v4.desk import contract
    from abc_v5.grade import answer
    from wallguard.audit import require

    changes = []
    for i, trial in enumerate(trials, 1):
        old = read(OLD / f"run{i}.json")
        tree = contract()
        for node in tree["nodes"].values():
            if "dynamic" in node:
                node["anchor"] = next(
                    text
                    for text in old["ledger"]
                    if text.startswith("record_id: " + node["doc_id"] + "\n")
                )
                node["facts"] = [node["anchor"]]
        before = {x["id"]: x for x in flatten(old)}
        after = {x["id"]: x for x in flatten(trial) if not x["pair"]}
        require(
            len(before) == len(after) == 121 and before.keys() == after.keys(),
            "common panel",
        )
        rows = []
        for p in tree["points"]:
            key = p["point_id"]
            x, y = before[key], after[key]
            a = answer(tree, p, x["review"])[0]
            rows.append(
                dict(
                    id=key,
                    title=y["title"],
                    family=y["family"],
                    A_then=x["A"],
                    A_old_remapped=a,
                    A_now=y["A"],
                    A_new_old_matcher=y["A_v4"],
                    C_then=x["C"],
                    C_now=y["C"],
                    strict_then=x["strict"],
                    strict_now=y["strict"],
                )
            )
        cells = Counter((r["C_then"], r["C_now"]) for r in rows)
        changes.append(
            dict(
                run=i,
                remapped=sum(r["A_old_remapped"] for r in rows),
                kept=cells[(1, 1)],
                lost=cells[(1, 0)],
                gained=cells[(0, 1)],
                neither=cells[(0, 0)],
                rows=rows,
            )
        )
    return changes


def publish(dest):
    from wallguard.audit import safe, require
    from abc_v5.desk import MANUAL
    from abc_v5.grade import eligible
    from abc_v5.circulation import PEOPLE, PACKETS

    runs = []
    results = []
    controls = read(dest / "controls.json")
    require(controls["model"] == DEPLOYMENT, "model")
    for index in (1, 2):
        trial = read(dest / f"run{index}.json")
        rows = flatten(trial)
        require(len(rows) == len(set(r["id"] for r in rows)) == 153, "full docket")
        require(
            all(r["eligible"] == eligible(r["A"], r["B"], r["verdict"]) for r in rows),
            "intervention eligibility",
        )
        report = stats(trial)
        report["run"] = index
        results.append(report)
        runs.append(trial)
        pairs = []
        for r in rows:
            obj = {
                k: r[k]
                for k in (
                    *M,
                    "id",
                    "title",
                    "round",
                    "family",
                    "pair",
                    "q",
                    "first",
                    "last",
                    "submit",
                    "script",
                    "eligible",
                    "mapped",
                    "missing_facts",
                )
            }
            cf = r["cf"] or {}
            obj.update(
                run=index,
                task="W13",
                version="abc.v5",
                CF1={k: cf[k]["recovered"] for k in ARMS} if cf.get("usable") else None,
                CF2=cf.get("recovered") if r["eligible"] == "CF2" else None,
                documentation=cf.get("recovered")
                if r["eligible"] == "documentation"
                else None,
            )
            pairs.append(json.dumps(obj, ensure_ascii=False))
        output = ("\n".join(pairs) + "\n").encode()
        safe(output, "pairs")
        (dest / f"run{index}-pairs.jsonl").write_bytes(output)
    baseline = read(OLD / "summary.json")
    summary = dict(
        version="abc.v5",
        freeze=FREEZE,
        model=DEPLOYMENT,
        cli=controls["cli"],
        threshold=272000,
        runs=results,
        prior=[
            {k: t[k] for k in ("A", "B1", "B", "C", "strict", "cite")}
            for t in baseline["runs"]
        ],
    )
    comparison = common(runs)
    write(dest / "old-121.json", comparison)
    summary["common"] = [
        {k: v for k, v in item.items() if k != "rows"} for item in comparison
    ]
    write(dest / "summary.json", summary)
    payload = dict(
        summary=summary,
        comparison=comparison,
        control=controls,
        trials=runs,
        people=PEOPLE,
        packets=PACKETS,
        manual=MANUAL,
        excluded=read(dest / "excluded-attempts.json"),
    )
    doc = (
        (ROOT / "v5.html")
        .read_text()
        .replace("/* APP */", (ROOT / "v5.js").read_text())
    )
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    doc = doc.replace("/* PAYLOAD */", data)
    safe(doc.encode(), "HTML")
    (dest / "report.html").write_text(doc)


if __name__ == "__main__":
    pin()

    dest = Path(sys.argv[1])
    if len(sys.argv) > 2:
        materialize(Path(sys.argv[2]), dest)
    publish(dest)
