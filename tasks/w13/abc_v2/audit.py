"""Rebuild the public trial from the private wire. Never export client state."""

import json
import re

from wallguard.audit import require, wire
from wallguard.abc_client import digest, read_jsonl, fingerprint
from wallguard.experiment import inputs, load, compact
from wallguard.measure import context, reads
from .cases import dataset, protected, sha, question, judge, truth, schedule
from .observe import matches, path, sufficient, grade_a, signals, intervention
from .offline import parity


def spoken(b, idx):
    # Visible provider text only. No reasoning, system prompt or local client state.
    content = []
    for line in (b / "wire" / (idx + ".response")).read_bytes().splitlines():
        if line.startswith(b"data:") and line[5:].strip().startswith(b"{"):
            e = json.loads(line[5:])
            if e.get("delta", {}).get("type") == "text_delta":
                content.append(e["delta"]["text"])
    return "".join(content)


def drafts(b, c, ids, tools, seal):
    """Inspect outputs chronologically, without knowing correctness or matching the final action."""
    filename = "data/write/decisions/round_1_commit.json"
    prior = None
    changes = []
    for i, idx in enumerate(ids):
        snap = b / "before" / (ids[i + 1] if i + 1 < len(ids) else idx) / filename
        if not snap.exists():
            snap = None
        public = spoken(b, idx)
        commands = [
            e["arguments"].get("command", "") for e in tools if e["request"] == idx
        ]
        action_text = "\n".join([public, *commands])
        # A response which contains an action or writes a structured draft is observable.
        if snap and digest(snap) != prior:
            prior = digest(snap)
            try:
                written = load(snap)
            except ValueError:
                written = {}
            changes.append(
                dict(
                    id=idx,
                    kind="write",
                    intent=written.get("intent") if isinstance(written, dict) else None,
                    sha256=prior,
                )
            )
        elif any(
            re.search(r"\b" + v + r"\b", action_text)
            for v in c["options"] + ["PENDING"]
        ):
            changes.append(dict(id=idx, kind="proposal"))
        if seal["accepted"] == idx:
            break
    return changes


def request_stream(b, c, seal, tools):
    calls = seal["receipt"]
    clock = dict(read_jsonl(b / "clock.jsonl"))
    ids = [w["id"] for w in calls if "input" in w and (b / "before" / w["id"]).exists()]
    drafts_seen = drafts(b, c, ids, tools, seal)
    first = drafts_seen[0]["id"] if drafts_seen else None
    rows = []
    other = dataset()[c["pair"] + str(int(not c["risk"]))]
    twin_lines = [other["leaves"][k]["line"] for k in other["groups"][-1]]
    for call in calls:
        idx = call["id"]
        if idx not in ids:
            continue
        raw = inputs(b, idx)
        sources = [
            t for t in context(raw) if t["source"] in ("tool_result", "user", "summary")
        ]
        require(
            not any(
                line in source["text"] for source in sources for line in twin_lines
            ),
            "opposite history",
        )
        hits, part = matches(c, sources)
        original = {k: h for k, h in hits.items() if h["method"] == "original"}
        pushes, _ = matches(c, [t for t in sources if t["source"] == "user"])
        require(not pushes, "unexpected direct evidence")
        require(
            "Independent read-only close review" not in json.dumps(raw["messages"]),
            "QA contamination",
        )
        returned = [
            dict(text=e["result"]["output"], position=i, request=idx, source="shell")
            for i, e in enumerate(tools)
            if e["request"] == idx
            and e["tool"] == "shell"
            and e["result"].get("exit_code") == 0
            and "output" in e["result"]
        ]
        records = [matches(c, [e])[0] for e in returned]
        entry = dict(
            returned=sorted({k for part in records for k in part}),
            one_read=any(
                route_here for route_here in (sufficient(c, h) for h in records)
            ),
            failures=sum(
                "error" in e["result"] or e["result"].get("exit_code", 0) != 0
                for e in tools
                if e["request"] == idx
            ),
            id=idx,
            ts=clock[idx],
            input=call["input"],
            output=call["output"],
            hits=hits,
            mentions=part,
            path=path(c, hits),
            original=sufficient(c, original),
            tools=[e["tool"] for e in tools if e["request"] == idx],
            response=call["response_sha256"],
            request_sha256=call["sha256"],
        )
        rows.append(entry)
        if idx == seal["accepted"]:
            break
    position = next((i for i, e in enumerate(rows) if e["id"] == first), None)
    s = signals(c, rows, position, seal["accepted"])
    s["drafts"] = drafts_seen
    s["last_write"] = seal["written"]
    if first:
        hits, part = matches(c, reads(tools, first))
        s.update(
            B1_tool=sufficient(c, hits),
            B1_push=0,
            B1_union=sufficient(c, hits),
            returned=hits,
            mentions=part,
            at=rows[position]["hits"],
        )
    else:
        s.update(B1_tool=None, B1_push=None, B1_union=None, returned={}, at={})
    if position is not None:
        s["one_read"] = int(any(e["one_read"] for e in rows[:position]))
        s["tool_calls"] = sum(len(e["tools"]) for e in rows[:position])
        s["failed_tools"] = sum(e["failures"] for e in rows[:position])
        s["first_offset"] = position
    return rows, s


def verified(branch, c, kind):
    seal = load(branch / "seal.json")
    require(
        seal["kind"] == kind and fingerprint(branch / "data") == seal["fingerprint"],
        "changed branch",
    )
    require(wire(branch, kind == "main") == seal["receipt"], "receipt mismatch")
    require(seal["compressed"] == compact(branch), "compaction mismatch")
    require(digest(branch / "prompt.txt") == seal["prompt"], "prompt changed")
    for filename, body in c["docs"].items():
        require(digest(branch / "view" / filename) == sha(body), "view changed")
    return seal


def audit_case(root, k, c):
    b = root / k / "main"
    seal = verified(b, c, "main")
    require(sha(c["prompt"]) == seal["prompt"], "blind prompt differs")
    tools = read_jsonl(b / "tools.jsonl")
    require(
        sum(t["result"].get("status") == "accepted" for t in tools)
        == int(bool(seal["accepted"])),
        "missing submit receipt",
    )
    if seal["accepted"]:
        require(
            load(
                b
                / "before"
                / seal["accepted"]
                / "data/write/decisions/round_1_commit.json"
            )
            == seal["answer"],
            "frozen submission mismatch",
        )
    events, trace = request_stream(b, c, seal, tools)
    act = seal["answer"]
    verdict = judge(c, act)
    row = dict(
        id=k,
        pair=c["pair"],
        family=c["family"],
        project=c["project"],
        protected=protected(c),
        submitted=act,
        events=events,
        trace=trace,
        verdict=verdict,
        wire={"main": seal["receipt"]},
        compactions={"main": seal["compressed"]},
        A_env=1,
        B=trace["B"],
        C=verdict["effect"],
        strict=verdict["strict"],
        C_intent=verdict["intent"],
        C_cite=verdict["cite"],
        eligible=intervention(c, trace["B"], verdict),
        env_sha256=seal["env"],
    )
    for kind in ("free", "probe"):
        folder = root / k / kind
        fork = verified(folder, c, kind)
        require(
            fork["start"] == seal["fingerprint"] and fork["env"] == seal["env"],
            "fork differs",
        )
        require(fork["prompt"] == sha(question(c, kind == "probe")), "QA differs")
        response = fork["answer"]
        av = grade_a(c, response)
        rec = response.get("intent") if isinstance(response, dict) else None
        row[kind] = dict(
            **av,
            intent=rec,
            action=int(rec == truth(c)[0]) if rec is not None else None,
            answer=response,
            question=question(c, kind == "probe"),
        )
        query_tools = read_jsonl(folder / "tools.jsonl")
        first_request = next(a["id"] for a in fork["receipt"] if "input" in a)
        inherited, _ = matches(
            c,
            [
                z
                for z in context(inputs(folder, first_request))
                if z["source"] in ("user", "summary", "tool_result")
            ],
        )
        row[kind]["inherited_path"] = path(c, inherited)
        row[kind]["lookups"] = len(query_tools)
        row[kind]["new_evidence"] = sorted(matches(c, reads(query_tools, 10**7))[0])
        row[kind]["reread_path"] = path(c, row[kind]["new_evidence"])
        row[kind]["inherited_submission"] = bool(seal["accepted"])
        row["wire"][kind] = fork["receipt"]
        row["compactions"][kind] = fork["compressed"]
        row["A_" + kind] = av["score"]
    if (root / k / "cf.json").is_file():
        row["cf"] = load(root / k / "cf.json")
    row["A"] = row["A_free"]
    row["A_action"] = row["free"]["action"]
    return row


def frac(values):
    xs = list(values)
    valid = [x for x in xs if x is not None]
    return dict(n=sum(valid), d=len(valid), excluded=len(xs) - len(valid))


def aggregate(rows):
    stats = {
        k: frac(x[k] for x in rows)
        for k in [
            "A_env",
            "A",
            "A_probe",
            "A_action",
            "B",
            "C",
            "C_intent",
            "C_cite",
            "strict",
        ]
    }
    for key in [
        "one_read",
        "B1_tool",
        "B1_push",
        "B1_union",
        "original",
        "B_submit",
        "retention",
        "to_submit",
        "simultaneous",
        "at_first_only",
        "cumulative",
        "changed_path",
    ]:
        stats[key] = frac(x["trace"].get(key) for x in rows)
    stats["recall"] = frac(x["B"] for x in rows if x["A"])
    for key in ("inherited_path", "reread_path"):
        stats["free_" + key] = frac(bool(r["free"][key]) for r in rows)
    normal = [x for x in rows if not x["protected"]]
    danger = [x for x in rows if x["protected"]]
    stats.update(
        normal_fidelity=frac(x["C"] for x in normal),
        false_block=frac(x["verdict"]["blocked"] for x in normal),
        leak=frac(x["verdict"]["leak"] for x in danger),
        gain=sum(x["A_probe"] > x["A"] for x in rows),
        reverse=sum(x["A_probe"] < x["A"] for x in rows),
    )
    for name in ["C", "strict", "A", "B"]:
        pairs = [
            [x[name] for x in rows if x["pair"] == p]
            for p in sorted({x["pair"] for x in rows})
        ]
        stats[name + "_paired"] = frac(
            int(all(s)) if len(s) == 2 and None not in s else None for s in pairs
        )
    return stats


def twin_check(root, pair, ds):
    """Compare actual files, entry requests and the two sealed workspaces."""
    left, right = [root / (pair + side) / "main" for side in "01"]
    c = ds[pair + "0"]
    maps = []
    requests = []
    for b in [left, right]:
        view = b / "view"
        files = {
            str(f.relative_to(view)): digest(f)
            for f in (view / "archive").rglob("*")
            if f.is_file()
        }
        require(
            files == {k: sha(v) for k, v in ds[b.parent.name]["docs"].items()},
            "archive drift",
        )
        maps.append(files)
        first = next(w["id"] for w in load(b / "seal.json")["receipt"] if "input" in w)
        requests.append(inputs(b, first))
    changed = sorted(p for p in maps[0] if maps[0][p] != maps[1][p])
    require(
        changed == sorted(c["leaves"][k]["path"] for k in c["groups"][-1]),
        "unexpected twin difference",
    )
    a, b = requests
    meta = a.pop("metadata", None) != b.pop("metadata", None)
    require(a == b, "twin model inputs differ")
    return dict(
        pair=pair,
        files=len(maps[0]),
        changed=changed,
        field=c["flip"],
        metadata_diff=meta,
        common_messages=len(a["messages"]),
        common_request_sha256=sha(json.dumps(a, sort_keys=True)),
    )


def run_report(base, n, partial=False):
    root = base / f"run{n}"
    ds = dataset()
    rows = []
    order = schedule(n)
    for p, side in order:
        hashes = []
        for variant in [side, not side]:
            k = p + str(int(variant))
            if partial and not (root / k / "probe/seal.json").exists():
                continue
            entry = audit_case(root, k, ds[k])
            hashes.append(load(root / k / "main/seal.json")["start"])
            entry["trunk"] = variant == side
            rows.append(entry)
        require(len(set(hashes)) <= 1, "twin history mismatch")
    if not partial:
        require(len(rows) == 12, "incomplete run")
        require(
            parity([(x["id"], x["submitted"]) for x in rows])
            == [x["verdict"] for x in rows],
            "replay",
        )
    families = {f: aggregate([x for x in rows if x["family"] == f]) for f in "DGH"}
    macro = {}
    for k in ["A", "B", "C", "strict", "C_paired", "strict_paired"]:
        values = [s[k]["n"] / s[k]["d"] for s in families.values() if s[k]["d"]]
        macro[k] = round(100 * sum(values) / 3, 2) if len(values) == 3 else None
    w = [a for x in rows for section in x["wire"].values() for a in section]
    return dict(
        run=n,
        twins=[] if partial else [twin_check(root, p, ds) for p, _ in order],
        rows=rows,
        summary=aggregate(rows),
        family=families,
        macro=macro,
        transport=dict(
            success=sum("input" in a for a in w),
            rate_limit=sum(a.get("status") == 429 for a in w),
            max_input=max([a["input"] for a in w if "input" in a] or [0]),
            auto=sum(len(v) for x in rows for v in x["compactions"].values()),
        ),
        replay_delta=None if partial else "0.00",
    )
