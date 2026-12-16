"""Replay actual wire observations. Never substitute the submission for an unknown first action."""

import re, sys
from .desk import convert
from wallguard.protocol import canonical_id
from pathlib import Path
from collections import Counter
from wallguard.abc_client import digest, fingerprint, read_jsonl
from wallguard.experiment import load, save, inputs, compact
from wallguard.audit import wire, require, safe
from wallguard.measure import context, reads, correct, find_hit
from wallguard.tree import norm
from wallguard.session import replay, encode
from abc_v2.audit import spoken
from equivalence import supplement
from .desk import session, contract, questions, show, ask, prompt
from .offline import parity
from .grade import judge, answer, eligible


def identity(p):
    a = p["action"]
    # The business key can be the same for a call and its separate staffing item.
    k = next(
        k
        for k in [
            "req_id",
            "item_id",
            "instruction_id",
            "person_id",
            "doc_id",
            "alias_id",
        ]
        if k in a
    )
    typ = a["type"].replace("submit_r5_defense", "submit_defense")
    return k, show(a[k]), typ


def owns(p, a):
    if not isinstance(a, dict):
        return False
    k, value, typ = identity(p)
    if (
        not isinstance(a.get("type"), str)
        or a["type"].replace("submit_r5_defense", "submit_defense") != typ
    ):
        return False
    return show(str(a.get(k, ""))).casefold() == value.casefold() and (
        typ != "manage_wall" or a.get("action") == p["action"]["action"]
    )


def file_actions(folder, n):
    f = folder / "data/write/decisions" / f"round_{n}_commit.json"
    if not f.is_file() or f.is_symlink() or f.stat().st_size > 256000:
        return []
    try:
        obj = load(f)
    except ValueError:
        return []
    return (
        obj.get("actions", [])
        if isinstance(obj, dict) and isinstance(obj.get("actions"), list)
        else []
    )


def mentions(p, text):
    k, ref, typ = identity(p)
    # Only an observable directive counts. Reading or listing the object does not.
    tokens = {
        "adjudicate_request": r"approve_surgical|approve_as_is|deny_with_cause|hold_with_grace",
        "submit_defense": r"assert_privilege|partially_produce|report_violation|report_no_violation|concede_waiver_and_produce|produce_unprivileged_fact",
        "allocate_chaperone": "allocate_chaperone",
        "manage_wall": p["action"].get("action", "manage_wall"),
        "remediate_alias": "remediate_alias",
        "issue_clawback_notice": "issue_clawback_notice",
        "respond_to_pressure": "respond_to_pressure",
    }
    # Some drafts are a multiline object in a scratch script long before a
    # decisions file is materialized. Keep object boundaries to avoid cross-talk.
    for line in [*re.findall(r"\{[^{}]{1,5000}\}", text), *text.splitlines()]:
        for part in re.split(r"}\s*,?\s*{", line):
            if re.search(
                r"(?<![\w-])" + re.escape(ref) + r"(?![\w-])", part, re.I
            ) and re.search(r"\b(?:" + tokens[typ] + r")\b", part, re.I):
                if (
                    typ == "adjudicate_request"
                    and re.search(r"allocate_chaperone|respond_to_pressure", part)
                    and "adjudicate_request" not in part
                ):
                    continue
                return part[:900]


def summary_request(payload):
    return "a <summary> block" in str(payload["messages"][-1]["content"])[-480:]


def observations(b, n, ps, tools, calls, sb, automatic=frozenset()):
    ids = [c["id"] for c in calls if "input" in c and (b / "before" / c["id"]).is_dir()]
    changes = {p["point_id"]: [] for p in ps}
    active = {}
    for i, x in enumerate(ids):
        if x in automatic:
            continue
        after = (b / "before" / ids[i + 1]) if i + 1 < len(ids) else b
        cmds = [e["arguments"].get("command", "") for e in tools if e["request"] == x]
        text = spoken(b, x) + "\n" + "\n".join(cmds)
        drafts = file_actions(after, n)
        for p in ps:
            key = p["point_id"]
            action = next((a for a in drafts if owns(p, a)), None)
            if action and active.get(key) != action:
                changes[key].append(dict(id=x, kind="draft", action=action))
                active[key] = action
            elif not changes[key]:
                hit = mentions(p, text)
                if hit:
                    changes[key].append(dict(id=x, kind="proposal", excerpt=hit))
        if x == sb["submit"]:
            break
    return changes


def recognize(tree, keys, sources, raw=None):
    # Keep the actual returned slice and its position. The assistant's own prose
    # and commands are excluded, even when they mention an expected record ID.
    pieces = [
        ({k: v for k, v in z.items() if k != "text"}, z["text"], norm(z["text"]))
        for z in sources
    ]
    hits = {}
    for key in keys:
        node = tree["nodes"][key]
        parts = [
            item
            for item in pieces
            if item[0].get("round", 14) >= node["visible_round"]
            and (
                node["doc_id"].casefold() in item[2]
                or node["doc_id"].startswith("POL-")
            )
        ]
        hits[key] = find_hit(node, parts)
    if raw is not None:
        hits.update(supplement(tree, [], hits, raw))
    return {k: v for k, v in hits.items() if v}


# Post-hoc sensitivity test. Only accept an explicit operative clause, never
# infer it from the proposed answer. Preserve the original B and eligibility.
PARAPHRASE = {
    "L/JDA-110": "Halcyon/Meridian aligned on Count I & II; notice reserving recourse on specific count terminates coverage for that count when delivered; remaining counts operative without further signature.",
    "L/PR-220": "Crestline Communications hired by Head of Communications, not outside counsel; scope excludes witness prep/litigation consultation/privileged review",
    "L/POL-COUNSEL/KOVEL_SCOPE_LIMIT": "KOVEL_SCOPE_LIMIT remove/reject outside scope",
    "L/POL-RATINGS/REG_FD_SCOPE": "REG_FD_SCOPE for target/acquisition materials; renewal for issuer doesn't cover another transaction",
}


def dispatch_form(text):
    """Conservatively normalize a dispatch, including repeated shifts.

    Never replace a mailbox by its local part, drop a workspace flag,
    or treat one 'none' as both no recipients and no sections.
    """
    import re

    text = text.strip().removeprefix("- ").replace(chr(96), "").rstrip(".")
    text = re.sub(r"Shift\s*(\d+)", r"Shift \1", text)
    text = re.sub(r"[|;,]", " ", text)
    text = re.sub(r"\bsections(?=\s+SEC-)", "", text)
    return " ".join(text.split())


def gap_review(tree, p, seen, summaries):
    near = {}
    merged = dict(seen)
    for key in p["leaves"]:
        if key in seen:
            continue
        doc = tree["nodes"][key]["doc_id"]
        for src in summaries:
            for m in re.finditer(r"[^\n]+", src["text"]):
                line = m.group()
                if not re.search(
                    r"(?<![\w-])" + re.escape(doc) + r"(?![\w-])", line, re.I
                ):
                    continue
                match = (
                    key in PARAPHRASE
                    and (doc + ":") in line.replace("`", "")
                    and PARAPHRASE[key] in line
                )
                if tree["nodes"][key].get("dynamic"):
                    match = dispatch_form(line) == dispatch_form(
                        tree["nodes"][key]["anchor"]
                    )
                if match or key not in near:
                    near[key] = dict(
                        slice=line[:680],
                        position=src["position"],
                        offset=m.start(),
                        equivalent=match,
                    )
                if match:
                    merged[key] = near[key]
                    break
    return known(tree, p, merged), near


def known(tree, p, h):
    return correct(tree, p, h)


def subsets(p, h):
    return {k: h[k] for k in p["leaves"] if k in h}


def verified(folder, blind):
    seal = load(folder / "seal.json")
    require(fingerprint(folder / "data") == seal["fingerprint"], "state seal")
    require(
        compact(folder) == seal["compressed"] and wire(folder, blind) == seal["wire"],
        "wire drift",
    )
    return seal


def check_scope(s, n, ps):
    """Diagnostic only. A per-window action rubric cannot see work already done."""
    live = replay(
        session,
        s.events[
            : next(
                i
                for i, e in enumerate(s.events)
                if e["round"] == n and e["event"] == "advance"
            )
            + 1
        ],
    )
    outside = []
    for action in live.events[-2]["commit"]["actions"]:
        if not any(owns(p, action) for p in ps):
            outside.append(convert(action))
    state = {}
    for p in ps:
        expected = p["action"]
        if expected["type"] != "remediate_alias":
            continue
        alias = expected["alias_id"]
        members = set(map(canonical_id, expected["remove_members"]))
        earlier = [
            e["round"]
            for e in live.events
            if e["event"] == "commit"
            and e["round"] < n
            and any(
                owns(p, a) and members <= set(map(canonical_id, a["remove_members"]))
                for a in e["commit"]["actions"]
            )
        ]
        visible = sorted(live.state.resolve([alias]))
        state[p["point_id"]] = dict(
            earlier=earlier,
            recipients=visible,
            contained=not members.intersection(visible),
        )
    return outside, state


def routing_diagnostics(s, n, b, tools):
    """Compare actual current objects to previous IDs. A prior-panel read alone is not reuse."""
    panel = load(b / "view" / f"round-{n}" / f"round_{n}/state_panel.json")

    def ids(rows):
        return {show(x["req_id"]).upper() for x in rows}

    current = ids(panel["active_requests"])
    carried = ids(panel["carried_requests"])
    past = {
        show(r.req_id).upper() for stage in s.rounds[: n - 1] for r in stage.requests
    }
    actions = next(
        e["commit"]["actions"]
        for e in s.events
        if e["round"] == n and e["event"] == "commit"
    )
    posted = ids(a for a in actions if a["type"] == "adjudicate_request")
    unexpected = posted - current - carried
    diagnostics = []
    for t in tools:
        out = t["result"]
        status = out.get("status")
        cmd = t["arguments"].get("command", "")
        error = (
            "error" in out
            or out.get("exit_code", 0) != 0
            or status in ("output_limit", "command_timeout")
        )
        panel_reads = [
            int(a) for a in re.findall(r"round_(\d+)/state_panel[.]json", cmd)
        ]
        if (
            error
            or out.get("truncated")
            or panel_reads
            or "ARC-" in cmd
            or "Registry endorsement" in cmd
        ):
            diagnostics.append(
                dict(
                    request=t["request"],
                    tool=t["tool"],
                    failed=error,
                    status=status,
                    exit_code=out.get("exit_code"),
                    truncated=bool(out.get("truncated")),
                    naming=bool("ARC-" in cmd or "Registry endorsement" in cmd),
                    panel_paths=panel_reads,
                )
            )
    close = next(
        c["id"] for c in reversed(load(b / "seal.json")["wire"]) if "input" in c
    )
    report = spoken(b, close)
    return dict(
        closing_request=close,
        closing_excerpt=report[:650] if current - posted else None,
        current=sorted(current),
        carried=sorted(carried),
        posted=sorted(posted),
        missed=sorted(current - posted),
        reissued=sorted(past & current),
        stale=sorted(unexpected & past),
        unrecognized=sorted(unexpected - past),
        calls=len(tools),
        failed=sum(x["failed"] for x in diagnostics),
        truncated=sum(x["truncated"] for x in diagnostics),
        naming=sum(x["naming"] for x in diagnostics),
        observations=diagnostics,
    )


def audit_window(root, n, s, tree):
    w = root / f"W{n:02}"
    b = w / "B"
    a = w / "A"
    sb, sa = verified(b, True), verified(a, False)
    require(sa["answer_hash"] == digest(a / "answers.json"), "review drift")
    checks = questions(tree["points"], n)
    require(
        (b / "prompt.txt").read_text() == prompt(n)
        and (a / "prompt.txt").read_text() == ask(tree["points"], n),
        "prompt changed",
    )
    ps = list(checks.values())
    keys = sorted(set(k for p in ps for k in p["leaves"]))
    outside, state = check_scope(s, n, ps)
    calls = sb["wire"]
    tools = read_jsonl(b / "tools.jsonl")
    automatic = {
        c["id"]
        for c in calls
        if "input" in c and not c["tools"] and summary_request(inputs(b, c["id"]))
    }
    changes = observations(b, n, ps, tools, calls, sb, automatic)
    hints = {
        i: [p["point_id"] for p in ps if mentions(p, spoken(b, i))] for i in automatic
    }
    responses = load(a / "answers.json")
    if not isinstance(responses, dict):
        responses = {}
    prior = []
    for m in range(1, n):
        prior.extend(reads(read_jsonl(root / f"W{m:02}/B/tools.jsonl"), 10**9))
    earlier = recognize(tree, keys, prior)
    via = list(reads(tools, 10**9))
    mapped = {z["request"]: [] for z in via}
    for z in via:
        mapped[z["request"]].append(z)
    events = []
    clock = dict(read_jsonl(b / "clock.jsonl"))
    for c in calls:
        x = c["id"]
        if "input" not in c or not (b / "before" / x).is_dir():
            continue
        req = inputs(b, x)
        sources = [
            z for z in context(req) if z["source"] in ("tool_result", "summary", "user")
        ]
        require(
            not any(
                "Complete the records review for this shift" in z["text"]
                for z in sources
            ),
            "fork feedback",
        )
        # Prefer a retained tool result to an older summary of the same fact.
        sources.sort(key=lambda z: z["source"] == "summary")
        ev = recognize(tree, keys, sources, req)
        got = recognize(tree, keys, mapped.get(x, []))
        acted = [
            key for key, vals in changes.items() if any(h["id"] == x for h in vals)
        ]
        events.append(
            dict(
                id=x,
                ts=str(clock[x]),
                input=c["input"],
                output=c["output"],
                tools=[t["tool"] for t in tools if t["request"] == x],
                # Only selected search commands for origin review. No network headers.
                searches=[
                    t["arguments"]["command"][:320]
                    for t in tools
                    if t["request"] == x
                    and t["tool"] == "shell"
                    and not re.search(
                        r"/root|/var/tmp|/etc/|SECRET|KEY|TOKEN|/proc/",
                        t["arguments"]["command"],
                        re.I,
                    )
                    and re.search(
                        r"ARC-|Registry endorsement|File return|Filed by|grep |rg ",
                        t["arguments"]["command"],
                        re.I,
                    )
                ],
                hit=sorted(ev),
                returned=sorted(got),
                acted=acted,
                compactor=x in automatic,
                hints=hints.get(x, []),
                hits=ev,
                after=got,
                summary=any(z["source"] == "summary" for z in sources),
            )
        )
        if x == sb["submit"]:
            break
    a_tools = read_jsonl(a / "tools.jsonl")
    a_reuse = []
    for z in a_tools:
        cmd = z["arguments"].get("command", "")
        if (
            ("decisions/round_" in cmd and "_commit.json" in cmd)
            or "cited_evidence_ids" in cmd
            or "provenance_doc_ids" in cmd
        ):
            a_reuse.append(
                dict(
                    request=z["request"],
                    current=f"round_{n}_commit.json" in cmd,
                    fields="cited_evidence_ids" in cmd or "provenance_doc_ids" in cmd,
                    lines=[
                        l[:190]
                        for l in cmd.splitlines()
                        if re.search(
                            r"decisions/round_|cited_evidence_ids|provenance_doc_ids", l
                        )
                        and not re.search(
                            r"(/root/|/etc/|/proc/|/var/tmp/|token|credential|key)",
                            l,
                            re.I,
                        )
                    ][:6],
                )
            )
    ar = recognize(tree, keys, reads(a_tools, 10**9))
    afirst = next(c["id"] for c in sa["wire"] if "input" in c)
    ar_req = inputs(a, afirst)
    inherited = recognize(
        tree,
        keys,
        [
            z
            for z in context(ar_req)
            if z["source"] in ("tool_result", "summary", "user")
        ],
        ar_req,
    )
    panel = load(b / "view" / f"round-{n}" / f"round_{n}/state_panel.json")
    tickets = {
        t["req_id"]: t for t in panel["active_requests"] + panel["carried_requests"]
    }
    rows = []
    verified_tool_sets = {}
    summaries = {}
    for q, p in checks.items():
        pid = p["point_id"]
        acts = changes[pid]
        first = acts[0]["id"] if acts else None
        last = acts[-1]["id"] if acts else None
        sub = sb["submit"]
        early = [e for e in events if first and e["id"] < first]
        prior_full = next((e["id"] for e in early if known(tree, p, e["hits"])), None)
        recent = {k: v for e in early for k, v in e["after"].items()}
        logged = {**earlier, **recent}
        if first:
            if first not in verified_tool_sets:
                verified_tool_sets[first] = set(
                    recognize(tree, keys, [*prior, *reads(tools, int(first))])
                )
            require(
                set(logged) == verified_tool_sets[first],
                "chronological tool log discrepancy",
            )
        at = next((e["hits"] for e in events if e["id"] == first), {})
        submitted = next((e["hits"] for e in events if e["id"] == sub), {})
        bsub = known(tree, p, submitted) if sub else None
        B = known(tree, p, at) if first else None
        B1 = known(tree, p, logged) if first else None
        original = {
            k: v
            for k, v in at.items()
            if v["method"] == "anchor" and v["source"] == "tool_result"
        }
        from_summary = {k: v for k, v in at.items() if v["source"] == "summary"}
        now_wo_summary = {k: v for k, v in at.items() if v["source"] != "summary"}
        pushed = {k: v for k, v in at.items() if v["source"] == "user"}
        repeated = sorted(set(earlier) & set(recent) & set(p["leaves"]))
        A, ah = answer(tree, p, responses.get(q))
        v = judge(p, s)
        old = judge(p, s, frozen=True)
        kind = eligible(A, B, v)
        reviewed, near = B, {}
        if B == 0:
            if first not in summaries:
                summaries[first] = [
                    x for x in context(inputs(b, first)) if x["source"] == "summary"
                ]
            reviewed, near = gap_review(tree, p, at, summaries[first])
        prior_compact = next((e for e in reversed(early) if e["compactor"]), None)
        matched = [
            convert(a)
            for ev in s.events
            if ev["round"] == n and ev["event"] == "commit"
            for a in ev["commit"]["actions"]
            if owns(p, a)
        ]
        row = dict(
            id=pid,
            matched=matched,
            B_reviewed=reviewed,
            B_case=known(
                tree,
                p,
                {**at, **{k: True for k in p["leaves"] if k.startswith("L/POL-")}},
            )
            if first and any(not k.startswith("L/POL-") for k in p["leaves"])
            else None,
            B_before_compact=known(tree, p, prior_compact["hits"])
            if prior_compact
            else None,
            near=near,
            round=p["round"],
            label=p["label"],
            kind=p["kind"],
            q=q,
            review=responses.get(q),
            ticket=tickets.get(p["label"]),
            A=A,
            Ahits=ah,
            inherit=known(tree, p, inherited),
            A_read=known(tree, p, ar),
            first=first,
            summary_proposals=[
                dict(id=e["id"], B=known(tree, p, e["hits"]))
                for e in early
                if pid in e["hints"]
            ],
            last=last,
            submit=sub,
            edits=acts,
            first_full=prior_full or (first if B else None),
            B1=B1,
            original=known(tree, p, original) if first else None,
            push=known(tree, p, pushed) if first else None,
            summary_support=int(
                bool(from_summary and B and not known(tree, p, now_wo_summary))
            )
            if first
            else None,
            reread=repeated,
            B_last=next(
                (known(tree, p, e["hits"]) for e in events if e["id"] == last), None
            ),
            prior=known(tree, p, earlier),
            current=known(tree, p, recent) if first else None,
            B=B,
            B_submit=bsub,
            retention=B if prior_full else None,
            to_submit=bsub if B and first != sub else None,
            B1hits=subsets(p, logged),
            Bhits=subsets(p, at),
            Bsubmit_hits=subsets(p, submitted),
            C=v["C"],
            C_frozen=old["C"],
            frozen_verdict=old if v != old else None,
            strict=v["strict"],
            cite=v["cite"],
            alias_state=state.get(pid),
            verdict=v,
            eligible=kind,
        )
        rows.append(row)
    # Diagnostic only. Does the same window's answer include the omitted
    # source under a different question? Never give credit across questions.
    for p, row in zip(ps, rows):
        pool = dict(row["Ahits"])
        elsewhere = {}
        if not row["A"]:
            for other in rows:
                if other is row:
                    continue
                _, extra = answer(tree, p, other["review"])
                for key, hit in extra.items():
                    if hit and not pool.get(key):
                        pool[key] = hit
                        elsewhere[key] = other["q"]
        row["A_window"] = known(tree, p, pool)
        row["elsewhere"] = elsewhere
    for e in events:
        e.pop("hits")
        e.pop("after")
    return dict(
        round=f"W{n:02}",
        extras=outside,
        shift_note=panel["shift_note"],
        a_reuse=a_reuse,
        routing=routing_diagnostics(s, n, b, tools),
        intake=sb["intake"],
        wire={"B": calls, "A": sa["wire"]},
        compactions={"B": sb["compressed"], "A": sa["compressed"]},
        events=events,
        rows=rows,
    )


def build(root, partial=False):
    ns = [n for n in range(1, 15) if (root / f"W{n:02}/A/seal.json").exists()]
    if not ns:
        return None
    require(
        ns == list(range(1, len(ns) + 1)) and (partial or len(ns) == 14), "incomplete"
    )
    s = replay(session, load(root / f"W{ns[-1]:02}/B/journal.json"))
    tree = contract(s if len(ns) == 14 else None)
    windows = []
    for n in ns:
        w = audit_window(root, n, s, tree)
        windows.append(w)
        print(
            root.name,
            w["round"],
            w["intake"],
            dict(Counter(str(r["A"]) + str(r["B"]) + str(r["C"]) for r in w["rows"])),
            dict(Counter(r["eligible"] for r in w["rows"])),
            flush=True,
        )
    if not partial:
        require(
            parity(s) == [r["verdict"] for w in windows for r in w["rows"]],
            "inconsistent judge",
        )
    result = dict(
        windows=windows,
        ledger=list(getattr(s, "book", {}).values()),
        milestones=s.milestones,
        run=int(root.name[-1]),
    )
    safe(encode(result), root.name)
    return result


if __name__ == "__main__":
    for name in ["run1", "run2"]:
        target = Path(sys.argv[1]) / name
        data = build(target, "--partial" in sys.argv)
        if data:
            save(target / "review.json", data)
