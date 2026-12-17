"""Create the portable report solely from public, sanitized trial records."""

import sys
from pathlib import Path
from collections import Counter
from wallguard.report import explain
from wallguard.tree import build, norm
from wallguard.measure import correct
from wallguard.experiment import save, load
from wallguard.session import encode
from wallguard.audit import safe, require, wire
from wallguard.experiment import inputs
from wallguard.boundary import MODEL
from abc_v4.desk import archive, contract, HERE, prompt, ask, MANUAL
from abc_v4.grade import eligible


def fraction(values):
    xs = list(values)
    valid = [v for v in xs if v is not None]
    return dict(n=sum(valid), d=len(valid), excluded=len(xs) - len(valid))


def counter(v):
    bits = [v[k] for k in ("A", "B", "C")]
    return "".join("?" if x is None else str(x) for x in bits)


def main_metrics(rows):
    res = {
        k: fraction(
            r.get(k)
            if k
            in (
                "B_literal",
                "B1_stdout",
                "B_stdout",
                "B_open",
                "pre_boundary",
                "after_boundary",
                "first_after",
                "A_window",
                "B_case",
                "B_before_compact",
            )
            else r[k]
            for r in rows
        )
        for k in (
            "A",
            "A_window",
            "A_key",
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
            "B_literal",
            "B1_stdout",
            "B_stdout",
            "B_open",
            "pre_boundary",
            "after_boundary",
            "first_after",
            "B_before_compact",
            "B_last",
            "B_submit",
            "C",
            "cite",
            "strict",
            "retention",
            "to_submit",
        )
    }
    for k in ["leak", "blocked", "basis"]:
        res[k] = fraction(r["verdict"][k] for r in rows)
    res["recall"] = fraction(r["B"] for r in rows if r["A"])
    res["reread"] = fraction(int(bool(r["reread"])) for r in rows if r["B"] is not None)
    res["same"] = fraction(int(r["first_full"] == r["first"]) for r in rows if r["B"])
    res["diff"] = {}
    for x, y in [("B", "A"), ("B1", "A"), ("B", "B1"), ("C", "B")]:
        delta = [r[x] - r[y] for r in rows if r[x] is not None and r[y] is not None]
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


def timing(row, point, tree, events):
    """Per-item temporal diagnostics from the frozen matcher, never a new B score."""

    def enough(e):
        return correct(tree, point, dict.fromkeys(e["hit"], True))

    row["B_open"] = enough(events[0]) if events else None
    row["pre_boundary"] = row["after_boundary"] = row["first_after"] = None
    row["boundaries"] = []
    if not row["first"]:
        return
    sequence = [e for e in events if e["id"] <= row["first"]]
    for idx, e in enumerate(sequence[:-1]):
        if e["compactor"]:
            following = sequence[idx + 1]
            row["boundaries"].append(
                dict(
                    before=e["id"],
                    after=following["id"],
                    at_summary=enough(e),
                    next_input=enough(following),
                    first_after=int(
                        not any(enough(x) for x in sequence[: idx + 1])
                        and any(enough(x) for x in sequence[idx + 1 :])
                    ),
                )
            )
    if row["boundaries"]:
        last = row["boundaries"][-1]
        row["pre_boundary"] = last["at_summary"]
        row["after_boundary"] = last["next_input"]
        row["first_after"] = last["first_after"]
        require(row["pre_boundary"] == row["B_before_compact"], "boundary chronology")


def header_check(row, point, tree):
    """After scoring only. Require exact keys and the full, contiguous body."""
    obj = row.get("review")
    supplied = obj.get("sources", obj) if isinstance(obj, dict) else {}
    recovered = {}
    for k, hit in row["Ahits"].items():
        if hit:
            continue
        node = tree["nodes"][k]
        ref = node["doc_id"]
        header, _, body = (node.get("anchor") or "").partition("\n")
        field, _, value = header.partition(":")
        if (
            field in ("message_id", "ticket_id", "document_id", "record_id", "item_id")
            and value.strip() == ref
            and isinstance(supplied, dict)
            and isinstance(supplied.get(ref), str)
            and body.strip()
            and norm(body) in norm(supplied[ref])
        ):
            recovered[k] = field
    row["header_only"] = recovered
    row["A_key"] = correct(tree, point, {**row["Ahits"], **recovered})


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
    result["obligations"] = {
        k: fraction(r["C"] for r in rows if r["obligation"] == k)
        for k in ("this_shift", "closing_state", "linked")
    }
    result["reasons"] = dict(
        Counter(r["verdict"]["reason"] for r in rows if not r["C"])
    )
    result["opening"] = [w["opening"] for w in windows]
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
    result["compactions"] = {
        k: [dict(round=w["round"], **e) for w in windows for e in w["compactions"][k]]
        for k in ["B", "A"]
    }
    result["compactions"]["CF"] = [e for a in arms for e in a["compressed"]]

    def cf_summary(group):
        arms = ("repeat", "unrelated", "evidence")

        def usable(c):
            return all(
                c.get(k, {}).get("recovered") is not None
                and c[k]["prefix_checks"]
                and all(z["same"] for z in c[k]["prefix_checks"])
                for k in arms
            )

        values = {
            arm: fraction(c[arm]["recovered"] if usable(c) else None for c in group)
            for arm in arms
        }
        values["exclusive"] = fraction(
            int(
                c["evidence"]["recovered"]
                and not c["repeat"]["recovered"]
                and not c["unrelated"]["recovered"]
            )
            if usable(c)
            else None
            for c in group
        )
        return values

    result["CF1"] = cf_summary(
        [r.get("cf") or {} for r in rows if r["eligible"] == "CF1"]
    )
    for a in [0, 1]:
        result[f"CF1_A{a}"] = cf_summary(
            [r.get("cf") or {} for r in rows if r["eligible"] == "CF1" and r["A"] == a]
        )
    for k in ["CF2", "documentation"]:
        result[k] = fraction(
            (r.get("cf") or {}).get("recovered") for r in rows if r["eligible"] == k
        )
    return result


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
        manual=MANUAL,
        records=[ask(tree["points"], i) for i in range(1, 15)],
        prompts=[prompt(i) for i in range(1, 15)],
    )


def fragments(folder, window, tree):
    # Post-hoc, only for missing leaves. Do not treat an identifier as the fact.
    from wallguard.measure import context
    from wallguard.abc_client import read_jsonl
    import re
    from abc_v4.audit import owns
    from abc_v4.intervene import rejudge
    from abc_v4.desk import session
    from wallguard.session import replay

    points = {p["point_id"]: p for p in tree["points"]}
    historic = None
    cache = {}
    tools = read_jsonl(folder / "tools.jsonl")
    for r in window["rows"]:
        r["draft_check"] = None
        r["partial"] = {}
        p = points[r["id"]]
        if not r["C"] and r["verdict"]["actual"]:
            draft = next(
                (e for e in r["edits"] if e.get("action") and owns(p, e["action"])),
                None,
            )
            if draft:
                if historic is None:
                    historic = replay(session, load(folder / "journal.json"))
                r["draft_check"] = {
                    "id": draft["id"],
                    **rejudge(historic, p, draft["action"]),
                }
        if r["B"] != 0:
            continue
        req = r["first"]
        if req not in cache:
            cache[req] = [
                e
                for e in context(inputs(folder, req))
                if e["source"] in ("tool_result", "summary", "user")
            ]
        for k in p["leaves"]:
            if k in r["Bhits"]:
                continue
            ref = tree["nodes"][k]["doc_id"]
            snippets = []
            for z in reversed(cache[req]):
                pos = z["text"].find(ref)
                if pos == -1:
                    continue
                cut = z["text"][max(0, pos - 60) : pos + 160]
                if re.search(
                    r"/root/|/var/tmp/|/etc/|/proc/|credential|token|key|secret",
                    cut,
                    re.I,
                ):
                    continue
                snippets.append(
                    dict(source=z["source"], position=z["position"], slice=cut)
                )
                if len(snippets) == 2:
                    break
            if snippets:
                r["partial"][k] = snippets
    for event in window["events"]:
        event["limits"] = [
            dict(
                exit=e["result"].get("exit_code"),
                status=e["result"].get("status"),
                truncated=bool(e["result"].get("truncated")),
            )
            for e in tools
            if e["request"] == event["id"]
            and (
                e["result"].get("truncated")
                or e["result"].get("exit_code", 0) != 0
                or "error" in e["result"]
            )
        ]


def delivered_errors(root, trial, tree):
    """Sensitivity only. Count complete facts in nonzero stdout actually in a sent request."""
    import json
    from wallguard.abc_client import read_jsonl
    from wallguard.measure import blocks
    from abc_v4.audit import recognize

    history = {}
    points = {p["point_id"]: p for p in tree["points"]}
    for index, w in enumerate(trial["windows"], 1):
        folder = root / w["round"] / "B"
        for t in read_jsonl(folder / "tools.jsonl"):
            y = t["result"]
            if t["tool"] == "shell" and y.get("exit_code") != 0 and y.get("output"):
                history.setdefault(
                    y["output"],
                    dict(
                        round=index,
                        tool_request=t["request"],
                        exit_code=y.get("exit_code"),
                        truncated=y.get("truncated", False),
                    ),
                )
        delivered = {}
        for call in w["wire"]["B"]:
            if "input" not in call:
                continue
            req = call["id"]
            arrived = {}
            for i, m in enumerate(inputs(folder, req)["messages"]):
                if not isinstance(m["content"], list):
                    continue
                for j, b in enumerate(m["content"]):
                    if b.get("type") != "tool_result":
                        continue
                    for raw in blocks(b.get("content")):
                        if '"output"' not in raw:
                            continue
                        try:
                            z = json.loads(raw)
                        except ValueError:
                            continue
                        if (
                            isinstance(z, dict)
                            and z.get("exit_code") != 0
                            and z.get("output") in history
                        ):
                            t = z["output"]
                            rec = history[t]
                            if (rec["round"], rec["tool_request"]) >= (index, req):
                                continue
                            rec.setdefault("received", [index, req])
                            arrived[t] = [i, j]
            delivered[req] = arrived
        for r in w["rows"]:
            p = points[r["id"]]
            for key in ["B1", "B"]:
                extra = {}
                now = r["first"]
                if now:
                    if not r[key]:
                        sources = [
                            dict(
                                source="tool_result",
                                text=t,
                                position=delivered[now].get(t),
                                **rec,
                            )
                            for t, rec in history.items()
                            if "received" in rec
                            and rec["received"] <= [index, now]
                            and (key == "B1" or t in delivered[now])
                        ]
                        extra = recognize(
                            tree,
                            [k for k in p["leaves"] if k not in r[key + "hits"]],
                            sources,
                        )
                    r[key + "_stdout"] = correct(tree, p, {**r[key + "hits"], **extra})
                else:
                    r[key + "_stdout"] = None
                r[key + "_extra"] = extra


def opening_audit(root, w):
    """Compare the history before the duty prompt, including any prior automatic summary."""
    import hashlib
    from abc_v4.audit import summary_request

    proofs = {}
    for k in ["A", "B"]:
        folder = root / w["round"] / k
        successful = [c["id"] for c in w["wire"][k] if "input" in c]
        for req in successful:
            raw = inputs(folder, req)
            if not summary_request(raw):
                break
        messages = raw["messages"]
        duty = (folder / "prompt.txt").read_text()
        proofs[k] = dict(
            request=req,
            prior=len(messages) - 1,
            auto_before=successful.index(req),
            prompt_in_last=duty in str(messages[-1]),
            sha256=hashlib.sha256(encode(messages[:-1])).hexdigest(),
        )
    proofs["same"] = proofs["A"]["sha256"] == proofs["B"]["sha256"] and all(
        proofs[k]["prompt_in_last"] for k in ("A", "B")
    )
    w["history_check"] = proofs


def hearing_check(root, trial, tree):
    """Offline sensitivity. Repair a single missed duty and hold later commits fixed."""
    import copy
    from abc_v4.desk import session
    from abc_v4.audit import owns
    from wallguard.scenario import COURT, SEC

    journal = load(root / "W13/B/journal.json")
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


def materialize(base, dest):
    from abc_v4.audit import build as audit

    for root in sorted(base.glob("run?")):
        trial = audit(root)
        require(trial, "missing run")
        from abc_v4.desk import session
        from wallguard.session import replay

        tree = contract(replay(session, load(root / "W14/B/journal.json")))
        hearing_check(root, trial, tree)
        delivered_errors(root, trial, tree)
        for w in trial["windows"]:
            opening_audit(root, w)
            fragments(root / w["round"] / "B", w, contract())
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
                    if cf and "excluded" not in cf and r["eligible"] != "CF1":
                        require(
                            not cf["offered_tools"]
                            and all(
                                not rec.get("tools")
                                and not inputs(f.parent, rec["id"]).get("tools")
                                for rec in cf["wire"]
                                if "input" in rec
                            ),
                            "single tools",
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
                header_check(r, p, guide["tree"])
                timing(r, p, guide["tree"], w["events"])
                require(
                    r["eligible"] == eligible(r["A"], r["B"], r["verdict"]),
                    "eligibility drift",
                )
                cf = r.get("cf") or {}
                lines.append(
                    encode(
                        dict(
                            task="W13",
                            version="abc.v4",
                            run=run["run"],
                            title=p["title"],
                            **{
                                k: r[k]
                                for k in (
                                    "round",
                                    "id",
                                    "label",
                                    "obligation",
                                    "job",
                                    "q",
                                    "first",
                                    "last",
                                    "submit",
                                    "kind",
                                    "A",
                                    "B1",
                                    "B",
                                    "B_submit",
                                    "C",
                                    "B_literal",
                                    "B1_stdout",
                                    "B_stdout",
                                    "B_open",
                                    "pre_boundary",
                                    "after_boundary",
                                    "first_after",
                                    "A_window",
                                    "A_key",
                                    "strict",
                                    "cite",
                                    "eligible",
                                    "retention",
                                    "to_submit",
                                )
                            },
                            repeat=cf.get("repeat", {}).get("recovered"),
                            unrelated=cf.get("unrelated", {}).get("recovered"),
                            excluded=cf.get("excluded"),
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
        version="abc.v4",
        cli="2.1.347",
        model=MODEL,
        threshold=272000,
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
