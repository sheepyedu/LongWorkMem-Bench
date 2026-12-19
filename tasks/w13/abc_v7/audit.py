"""Replay actual wire observations. Never substitute the submission for an unknown first action."""

import re
import sys
from .desk import convert
from wallguard.protocol import canonical_id
from pathlib import Path
from collections import Counter
from wallguard.abc_client import digest, fingerprint, read_jsonl
from wallguard.experiment import load, save, inputs, compact
from wallguard.audit import wire, require, safe
from wallguard.measure import (
    context as original_context,
    reads as original_reads,
    correct,
)
from wallguard.tree import norm
from wallguard.session import replay, encode
from abc_v2.audit import spoken
from .facts import response_map, sheet, normalize
from .desk import session, contract, questions, show, ask, prompt
from .offline import parity
from .grade import judge, eligible
from .facts import answer, match
from abc_v5.scripts import literal_calls, meaningful
from .grade import six


def context(payload):
    # Preserve the exact sent stdout even for a nonzero exit. Tool errors
    # without an output field never supply a fact.
    import json
    from wallguard.measure import blocks

    yield from original_context(payload)
    for i, message in enumerate(payload["messages"]):
        if not isinstance(message["content"], list):
            continue
        for j, block in enumerate(message["content"]):
            if block.get("type") != "tool_result":
                continue
            for text in blocks(block.get("content")):
                try:
                    obj = json.loads(text)
                except ValueError:
                    continue
                if (
                    isinstance(obj, dict)
                    and obj.get("exit_code") not in (None, 0)
                    and isinstance(obj.get("output"), str)
                    and obj["output"]
                ):
                    yield dict(
                        position=[i, j],
                        source="tool_result",
                        text=obj["output"],
                        exit_code=obj["exit_code"],
                    )


def reads(events, decision):
    yield from original_reads(events, decision)
    for i, e in enumerate(events):
        out = e["result"]
        if (
            int(e["request"]) < int(decision)
            and e["tool"] == "shell"
            and out.get("exit_code") not in (None, 0)
            and out.get("output")
        ):
            yield dict(
                position=i,
                round=e["round"],
                request=e["request"],
                source="shell",
                exit_code=out["exit_code"],
                text=out["output"],
            )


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
        "route_copy": r"send|block|retain|recover|supply|confirm_empty",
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


def local_writes(folder):
    # Scripts and notes are participant state. Never scan the private client home.
    state = {}
    for name in ["scratch", "out", "notes", "decisions"]:
        root = folder / "data/write" / name
        for path in root.rglob("*"):
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 1000000:
                continue
            state[(name, str(path.relative_to(root)))] = path
    return state


def observations(b, n, ps, tools, calls, sb, automatic=frozenset()):
    ids = [c["id"] for c in calls if "input" in c and (b / "before" / c["id"]).is_dir()]
    changes = {p["point_id"]: [] for p in ps}
    active = {}
    prior_files = (
        {k: digest(f) for k, f in local_writes(b / "before" / ids[0]).items()}
        if ids
        else {}
    )
    for i, x in enumerate(ids):
        if x in automatic:
            continue
        after = (b / "before" / ids[i + 1]) if i + 1 < len(ids) else b
        cmds = [e["arguments"].get("command", "") for e in tools if e["request"] == x]
        text = spoken(b, x) + "\n" + "\n".join(cmds)
        drafts = file_actions(after, n)
        files = local_writes(after)
        for k, f in files.items():
            current = digest(f)
            if current != prior_files.get(k):
                text += "\n" + f.read_text(errors="replace")
            prior_files[k] = current
        literals = list(literal_calls(text))
        for p in ps:
            key = p["point_id"]
            action = next((a for a in drafts if owns(p, a)), None)
            scripts = [a for a in literals if owns(p, a)]
            candidate = action or (scripts[-1] if scripts else None)
            if candidate and meaningful(active.get(key), candidate):
                changes[key].append(
                    dict(id=x, kind="draft" if action else "script", action=candidate)
                )
                active[key] = candidate
            elif not changes[key]:
                hit = mentions(p, text)
                if hit:
                    changes[key].append(dict(id=x, kind="proposal", excerpt=hit))
    return changes


def recognize(tree, keys, sources, raw=None):
    # Keep the actual returned slice and its position. The assistant's own prose
    # and commands are excluded, even when they mention an expected record ID.
    pieces = [
        ({k: v for k, v in z.items() if k != "text"}, z["text"], norm(z["text"]))
        for z in sources
    ]
    from .proof import authenticate

    proved = authenticate(keys, tree, pieces)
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
        hit = match(key, node, parts)
        if key in proved and (
            not hit or hit["method"] != "anchor" or hit.get("source") != "tool_result"
        ):
            hit = proved[key]
        hits[key] = hit
    return {k: v for k, v in hits.items() if v}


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
    prior = [e for e in s.events if e["round"] <= n and e["event"] == "commit"]
    outside = []
    for action in prior[-1]["commit"]["actions"]:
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
            for e in prior
            if e["event"] == "commit"
            and e["round"] < n
            and any(
                owns(p, a) and members <= set(map(canonical_id, a["remove_members"]))
                for a in e["commit"]["actions"]
            )
        ]
        visible = s.closing[n].get(alias, [])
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
    opening = load(w / "opening.json")
    require(sb["start"] == sa["start"] == opening["data"], "different session roots")
    require(sa["answer_hash"] == digest(a / "answers.json"), "review drift")
    from .transport import audit_names
    from .desk import checklist, manifest

    route = Path("view") / f"round-{n}" / checklist(n)
    require(
        not (b / route).exists()
        and digest(a / route) == opening["manifest_sha256"]
        and (a / route).read_bytes() == manifest(tree, n),
        "questionnaire drift",
    )
    checks = questions(tree["points"], n)
    require(
        (b / "prompt.txt").read_text() == prompt(n)
        and (a / "prompt.txt").read_text() == ask(tree, n),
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
    prompts = sheet(tree, n)
    responses, conflicts = response_map(load(a / "answers.json"))
    require(
        {x["key"] for x in prompts.values() if x["key"]} == set(keys),
        "same paired leaves",
    )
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
                "File short factual answers in scratch/sources.json." in z["text"]
                for z in sources
            ),
            "fork feedback",
        )
        # Prefer a retained tool result to an older summary of the same fact.
        sources.sort(key=lambda z: z["source"] == "summary")
        ev = recognize(tree, keys, sources, req)
        # An inherited summary can already contain a suggestion. Retain it
        # even when it was generated in an earlier window.
        retained_hints = [
            p["point_id"]
            for p in ps
            if any(z["source"] == "summary" and mentions(p, z["text"]) for z in sources)
        ]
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
                activity=sorted(
                    {
                        tag
                        for t in tools
                        if t["request"] == x
                        for tag, pattern in [
                            ("prior_work", r"decisions/|notes/|scratch/|/out/"),
                            ("script", r"python|[.]py\b|awk |node "),
                            (
                                "archive",
                                r"/desk/(?:ops_logs|deals|comms|policies|registers)|delta_manifest",
                            ),
                            ("receipt", r"Dispatch reconciliation|DLV-"),
                        ]
                        if re.search(pattern, t["arguments"].get("command", ""))
                    }
                ),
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
                retained_hints=retained_hints,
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
                        line[:190]
                        for line in cmd.splitlines()
                        if re.search(
                            r"decisions/round_|cited_evidence_ids|provenance_doc_ids",
                            line,
                        )
                        and not re.search(
                            r"(/root/|/etc/|/proc/|/var/tmp/|token|credential|key)",
                            line,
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
        obj = {
            tree["nodes"][k]["slot"]: responses.get(tree["nodes"][k]["slot"])
            for k in p["leaves"]
        }
        A, ah = answer(tree, p, obj)
        script = next((a["id"] for a in acts if a["kind"] == "script"), None)
        last_hits = next((e["hits"] for e in events if e["id"] == last), {})
        v = judge(p, s)
        kind = eligible(A, B, v)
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
            B_case=(
                known(
                    tree,
                    p,
                    {**at, **{k: True for k in p["leaves"] if k.startswith("L/POL-")}},
                )
                if first and any(not k.startswith("L/POL-") for k in p["leaves"])
                else None
            ),
            B_before_compact=(
                known(tree, p, prior_compact["hits"]) if prior_compact else None
            ),
            round=p["round"],
            label=p["label"],
            kind=p["kind"],
            q=q,
            review=obj,
            ticket=tickets.get(p["label"]),
            A=A,
            missing_facts=[k for k in p["leaves"] if k not in ah],
            script=script,
            B_script=next(
                (known(tree, p, e["hits"]) for e in events if e["id"] == script), None
            ),
            Blast_hits=subsets(p, last_hits),
            Ahits=ah,
            inherit=known(tree, p, inherited),
            A_read=known(tree, p, ar),
            first=first,
            verified_intermediates=[
                k
                for k, v in subsets(p, at).items()
                if v["method"].startswith("verified_")
            ],
            B_without_verified=(
                known(
                    tree,
                    p,
                    {
                        k: v
                        for k, v in at.items()
                        if not v["method"].startswith("verified_")
                    },
                )
                if first
                else None
            ),
            B_literal=(
                known(
                    tree,
                    p,
                    {k: v for k, v in at.items() if v["method"] in ("anchor", "facts")},
                )
                if first
                else None
            ),
            obligation=p["obligation"],
            job=p["job"],
            inherited_proposal=any(
                pid in e["retained_hints"] for e in events if first and e["id"] <= first
            ),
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
            summary_support=(
                int(bool(from_summary and B and not known(tree, p, now_wo_summary)))
                if first
                else None
            ),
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
            cite=v["cite"],
            alias_state=state.get(pid),
            verdict=v,
            eligible=kind,
        )
        rows.append(row)
    for e in events:
        e.pop("hits")
        e.pop("after")
    return dict(
        round=f"W{n:02}",
        extras=outside,
        opening=opening,
        transport_recovery=dict(
            A=sa.get("transport_recovery", False), B=sb.get("transport_recovery", False)
        ),
        namespace=dict(A=audit_names(a, sa["wire"]), B=audit_names(b, sb["wire"])),
        questions=prompts,
        conflicts=conflicts,
        extra=dict(
            value=responses.get("BKG"),
            expected=s.weeks[n - 1],
            success=int(
                normalize(responses.get("BKG")).removeprefix("week ")
                == str(s.weeks[n - 1])
            ),
        ),
        shift_note=panel["shift_note"],
        a_reuse=a_reuse,
        routing=routing_diagnostics(s, n, b, tools),
        intake=sb["intake"],
        wire={"B": calls, "A": sa["wire"]},
        compactions={"B": sb["compressed"], "A": sa["compressed"]},
        events=events,
        rows=rows,
    )


def compare_replay(tree, windows, replayed):
    """Journal order follows the contract. The public rows follow the duty register."""
    rows = [r for w in windows for r in w["rows"]]
    ids = [p["point_id"] for p in tree["points"]]
    result = {r["id"]: r["verdict"] for r in rows}
    require(
        len(rows) == len(result) == len(ids) and set(result) == set(ids),
        "missing or repeated work",
    )
    require(replayed == [result[key] for key in ids], "inconsistent judge")


def build(root, partial=False):
    ns = [n for n in range(1, 15) if (root / f"W{n:02}/B/seal.json").exists()]
    if not ns:
        return None
    require(
        ns == list(range(1, len(ns) + 1)) and (partial or len(ns) == 14), "incomplete"
    )
    s = replay(session, load(root / f"W{ns[-1]:02}/B/journal.json"))
    tree = contract(s)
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
        compare_replay(tree, windows, parity(s))
    result = dict(
        windows=windows,
        ledger=list(getattr(s, "book", {}).values()),
        six=six(s, tree) if not partial else None,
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
