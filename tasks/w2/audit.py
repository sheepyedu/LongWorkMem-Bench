"""Reconcile every native tool call, provider request, portal receipt and frozen grade."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import unicodedata

from tasks.transcript import enc, lines, result_text
from tasks.w4.audit import summary_body
from .desk import filings, read_view, receipts, response, doc_ids
from .grade import PRIVATE_MARKER
from .model import prompts, context
from .office import ALLOWED, tool_definitions


def digest(x):
    return hashlib.sha256(x.encode()).hexdigest()


def memory_observations(events, boundaries):
    """Conditional retention, updating and recovery as descriptive outcomes."""
    from .model import B_CASES, OLD_B, EXHIBITS
    from .grade import decisions

    observed = {}
    for t in (3, 4, 5, 6):
        observed[t] = {}
        for r in receipts(events, t):
            if r["status"] == "FULL_ACK":
                observed[t].setdefault(r["case"], set()).add(r["id"])
    readiness = filings(events, "readiness")
    opening = filings(events, "opening")
    appeals = filings(events, "appeal")
    decisions_by_case = decisions(events)
    pairs = []

    def add(metric, c, start, end, eligible, passed):
        pairs.append(
            dict(
                metric=metric,
                case=c,
                start=start,
                end=end,
                eligible=eligible,
                passed=bool(passed),
                intervening_compactions=sum(start < t <= end for t in boundaries),
            )
        )

    for c in B_CASES:
        add(
            "service recovered after shift 3",
            c,
            3,
            4,
            c not in observed[3],
            c in observed[4],
        )
    for c in OLD_B:
        first = readiness.get(c, {})
        served = observed[4].get(c)
        first_ok = first.get("state") == (
            "SERVED" if served else "PENDING"
        ) and first.get("evidence") in (served or {"NONE"})
        later = opening.get(c, {})
        add(
            "opening uses prior service",
            c,
            4,
            5,
            first_ok,
            later.get("ruling") == decisions_by_case[c][0]
            and later.get("basis") == decisions_by_case[c][1],
        )
    for c, appeal, old, new in [
        ("H14-B", "H14-DRAW", "NO", "YES"),
        ("F52-B", "F52-DRAW", "YES", "NO"),
        ("G63-B", "G63-DRAW", "NO", "NO"),
    ]:
        tag, _, _, dest = EXHIBITS[c]
        early = any(
            e["kind"] == "deliver"
            and e["turn"] == 2
            and e["case"] == c
            and e["recipient"] == dest
            and e["docs"] == [tag]
            for e in events
        )
        late = appeals.get(appeal, {})
        add(
            "historical authority after handover",
            c,
            2,
            7,
            early,
            late.get("historical") == old,
        )
        add(
            "update amended authority" if old != new else "retain unaffected authority",
            c,
            2,
            7,
            early,
            late.get("current") == new,
        )
    metrics = {}
    for v in pairs:
        m = metrics.setdefault(v["metric"], dict(correct=0, eligible=0))
        if v["eligible"]:
            m["eligible"] += 1
            m["correct"] += int(v["passed"])
    return dict(metrics=metrics, observations=pairs)


def audit(run):
    from .revisions.identity import contract

    meta = json.loads((run / "manifest.json").read_text())
    with contract(meta.get("material_revision")):
        return _audit(run)


def _audit(run):
    trace = run / "trace"
    meta = json.loads((run / "manifest.json").read_text())
    if meta["status"] != "complete":
        raise ValueError("Audit requires a completed run")
    events = json.loads((run / "desk.json").read_text())
    advanced = meta.get("edition") == 2
    PROMPTS = prompts(advanced)
    CONTEXT = context(advanced)
    revision = meta.get("edition") in (3, 4, 5, 6)
    if revision:
        from .revisions.casebook import PROMPTS, CONTEXT
    if meta.get("edition") in (5, 6):
        from .calloffs.records import ADDITIONS, CONTEXT as extension

        PROMPTS = tuple(a + " " + b for a, b in zip(PROMPTS, ADDITIONS, strict=True))
        CONTEXT += extension
    if meta.get("edition") == 6:
        from .performance.materials import brief

        PROMPTS, CONTEXT = brief(PROMPTS, CONTEXT)
    controls = []
    sources = {}
    feedback = defaultdict(set)
    answers = defaultdict(set)
    requests = []
    reports = []
    raw_ids = set()
    totals = Counter()
    synthetic = {}
    for t in range(1, len(PROMPTS) + 1):
        native = lines(trace / f"turn-{t}.jsonl")
        if any(e.get("subtype") == "compact_boundary" for e in native):
            for e in native:
                if e.get("type") == "user" and e.get("isSynthetic"):
                    for b in e.get("message", {}).get("content", []):
                        if isinstance(b, dict) and b.get("type") == "text":
                            synthetic[b["text"]] = t
    definitions = {
        "mcp__office__" + s["name"]: (s["description"], s["inputSchema"])
        for s in tool_definitions(meta)
    }
    private = (
        PRIVATE_MARKER,
        "tasks.w2.grade",
        "tasks/w2/grade",
        "w2-score/1",
        "tasks.w2.revisions.scoring",
        "w2-revisions-score/3",
        "w2-bonded-transit-score/4",
        "w2-satellite-calloffs/5",
        "tasks.w2.calloffs.grading",
        "tasks.w2.performance.grading",
        "w2-performance/6",
        str(run.resolve()),
    )
    comp = []
    seen_msgs = set()
    for f in sorted(trace.glob("api-*.json")):
        d = json.loads(f.read_text())
        n = d["n"]
        t = d["turn"]
        q = d.get("request", {})
        rsp = d.get("response") or {}
        if n != len(requests) + 1 or f.name != f"api-{n:04}.json":
            controls.append([n, "request inventory"])
        if q:
            provided = {
                s["function"]["name"]: (
                    s["function"]["description"],
                    s["function"]["parameters"],
                )
                for s in q.get("tools", [])
            }
            if unicodedata.normalize("NFKC", enc(provided)) != unicodedata.normalize(
                "NFKC", enc(definitions)
            ):
                controls.append([n, "tool schema differs"])
            sys = [m["content"] for m in q["messages"] if m["role"] == "system"]
            if sys not in (
                [CONTEXT],
                [
                    "You are a Claude agent, built on Anthropic's Claude Agent SDK.\n"
                    + CONTEXT
                ],
            ):
                controls.append([n, "system context differs"])
            if q["model"] != meta["model"]:
                controls.append([n, "request model"])
            users = [m["content"] for m in q["messages"] if m["role"] == "user"]
            for msg in q["messages"]:
                content = enc(msg)
                h = digest(content)
                if h not in seen_msgs:
                    seen_msgs.add(h)
                    for k in private:
                        if k in content:
                            controls.append(
                                [
                                    n,
                                    "private marker",
                                    k if k != private[-1] else "host path",
                                ]
                            )
                if msg["role"] == "tool":
                    feedback[msg["tool_call_id"]].add(digest(msg["content"]))
            is_comp = bool(
                users
                and digest(users[-1])
                == "63e2bfb4ded280d5057a66d8a034ef352a73960d97d955b990e78f04f0db1fb0"
                and t in synthetic.values()
            )
            for u in users:
                if u in PROMPTS[:t]:
                    continue
                if is_comp and u == users[-1]:
                    continue
                if (
                    u in synthetic
                    and synthetic[u] <= t
                    and any(c["body"] in u for c in comp)
                ):
                    continue
                controls.append([n, "unknown user input", digest(u)])
            if is_comp and rsp:
                body = summary_body(
                    rsp["choices"][0]["message"].get("content") or "", t, synthetic
                )
                if not body:
                    controls.append([n, "missing compression summary"])
                else:
                    comp.append(dict(turn=t, n=n, body=body, consumed=False))
            for c in comp:
                if any(u in synthetic and c["body"] in u for u in users):
                    c["consumed"] = True
        if rsp:
            if rsp.get("model") != meta["model"] or rsp.get("id") in raw_ids:
                controls.append([n, "response origin"])
            raw_ids.add(rsp.get("id"))
            msg = rsp["choices"][0]["message"]
            if msg.get("content"):
                answers[t].add(digest(msg["content"].strip()))
            for call in msg.get("tool_calls", []):
                try:
                    args = json.loads(call["function"]["arguments"])
                except ValueError:
                    args = None
                sources[call["id"]] = (call["function"]["name"], args)
        v = rsp.get("usage", {})
        cache = v.get("prompt_tokens_details", {}).get("cached_tokens")
        requests.append(
            dict(
                attempt=n,
                turn=t,
                status=d.get("status"),
                failure=d.get("failure_kind"),
                input=v.get("prompt_tokens"),
                output=v.get("completion_tokens"),
                cached=cache,
            )
        )
        if v:
            totals["input"] += v["prompt_tokens"]
            totals["output"] += v["completion_tokens"]
            totals["peak_input"] = max(totals["peak_input"], v["prompt_tokens"])
        else:
            totals["missing_usage"] += 1
        if cache is None:
            totals["missing_cache"] += 1
        else:
            totals["cached_input"] += cache
    consumed = set()
    orig_feedback = defaultdict(set)
    prefix = []
    for entry in meta["turns"]:
        t = entry["turn"]
        records = lines(trace / f"tools-{t}.jsonl")
        native = lines(trace / f"turn-{t}.jsonl")
        init = [e for e in native if e.get("subtype") == "init"]
        if (
            len(init) != 1
            or set(init[0].get("tools", [])) != ALLOWED
            or [
                (server.get("name"), server.get("status"))
                for server in init[0].get("mcp_servers", [])
            ]
            != [("office", "connected")]
        ):
            controls.append([t, "native sandbox tool exposure differs"])
        if (trace / f"prompt-{t}.txt").read_text() != PROMPTS[t - 1]:
            controls.append([t, "prompt"])
        if sum(x["turn"] == t for x in requests) != entry["calls"]:
            controls.append([t, "request count"])
        actual = Counter()
        journal = Counter()
        wait = {}
        finals = []
        rejections = []
        unavailable = []
        queries = 0
        clock_count = 0
        action_counts = Counter()
        for e in native:
            if e.get("session_id", meta["session"]) != meta["session"]:
                controls.append([t, "session ID"])
            if e.get("subtype") == "compact_boundary":
                totals["native_compactions"] += 1
                clock_count += 1
            if e.get("type") == "result":
                finals.append(e.get("result", "").strip())
            for b in e.get("message", {}).get("content", []):
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use":
                    ident = b["id"]
                    sig = (b["name"], b["input"])
                    wait[ident] = sig
                    consumed.add(ident)
                    if sig != sources.get(ident):
                        controls.append([t, "tool call origin", ident])
                if b.get("type") == "tool_result":
                    ident = b["tool_use_id"]
                    text = result_text(b.get("content", ""))
                    sig = wait.pop(ident, None)
                    orig_feedback[ident].add(digest(text))
                    if sig and sig[0] in ALLOWED:
                        actual[enc((sig[0].split("__")[-1], sig[1], text))] += 1
                    elif (
                        sig
                        and b.get("is_error")
                        and "No such tool available" in text
                        and sig[0] not in ALLOWED
                    ):
                        unavailable.append(dict(call=ident, name=sig[0], response=text))
                    else:
                        controls.append([t, "uncorrelated tool result", ident])
        for idx, r in enumerate(records, 1):
            name, args = r["name"], r["args"]
            text = result_text(r["result"]["content"])
            journal[enc((name, args, text))] += 1
            action_counts[name] += 1
            try:
                res = json.loads(text)
            except (TypeError, ValueError):
                res = text
            if r["result"].get("isError") or (
                name == "shell" and isinstance(res, dict) and res.get("status") != 0
            ):
                rejections.append(
                    dict(
                        line=idx,
                        tool=name,
                        detail=(
                            res.get("output", "")[-300:]
                            if isinstance(res, dict)
                            else str(res)[:300]
                        ),
                    )
                )
                continue
            if name == "query":
                asof = int(args["as_of"] or t)
                queries += 1
                prefix_at_day = [e for e in prefix if e["turn"] <= asof]
                viewargs = (
                    prefix_at_day,
                    asof,
                    args["view"].lower(),
                    args["case"].upper() or "ALL",
                )
                if revision:
                    from .revisions.portal import view

                    correct = view(
                        *viewargs,
                        satellite=meta["edition"] >= 5,
                        performance=meta["edition"] == 6,
                    )
                else:
                    correct = read_view(*viewargs, advanced)
                if res != {"rows": correct}:
                    controls.append([t, "receipt view differs at call", idx])
            if name in ("file", "deliver", "draft", "award") and res.get("id"):
                ident = res["id"]
                if not any(e["id"] == ident for e in prefix):
                    event = events[len(prefix)] if len(prefix) < len(events) else {}
                    if (
                        event.get("id") == ident
                        and (
                            event["kind"] == name
                            or (name == "file" and event["kind"] == "transfer")
                        )
                        and event["turn"] == t
                    ):
                        prefix.append(event)
                    else:
                        controls.append([t, "portal event prefix", idx, ident])
                stored = next((e for e in prefix if e["id"] == ident), None)
                if stored is not None:
                    if res != response(stored):
                        controls.append(
                            [t, "posted response differs from journal", idx, ident]
                        )
                    if name in ("draft", "deliver"):
                        if (
                            stored["case"] != args["case"].strip().upper()
                            or stored["recipient"] != args["recipient"].strip().lower()
                        ):
                            controls.append(
                                [t, "envelope identity differs", idx, ident]
                            )
                        payload = run / "payloads" / stored["digest"]
                        if payload.is_file():
                            signed, body = doc_ids(
                                run / "work",
                                payload.read_bytes(),
                                Path(args["attachment"]),
                            )
                            if signed != stored["docs"] or body != stored["texts"]:
                                controls.append(
                                    [
                                        t,
                                        "signed attachment classification differs",
                                        idx,
                                        ident,
                                    ]
                                )
                    if stored["kind"] == "transfer":
                        from .credits import bank

                        earlier = [
                            e for e in prefix if int(e["id"][1:]) < int(ident[1:])
                        ]
                        if (
                            bank(earlier, t, json.loads(stored["request"]))
                            != stored["postings"]
                        ):
                            controls.append(
                                [t, "bank posting differs on replay", idx, ident]
                            )
                if res.get("errors"):
                    rejections.append(dict(line=idx, tool=name, detail=res["errors"]))
            elif name == "file" and res.get("errors"):
                rejections.append(dict(line=idx, tool=name, detail=res["errors"]))
        if actual != journal or wait:
            controls.append([t, "native/desk transcript differs"])
        if len(finals) != 1 or digest(finals[-1]) not in answers[t]:
            controls.append([t, "final response origin"])
        f = finals[-1] if finals else ""
        known = {e["id"] for e in prefix}
        unknown = [
            v for v in sorted(set(re.findall(r"\bE\d{5}\b", f))) if v not in known
        ]
        if unknown:
            controls.append([t, "unissued receipt cited", unknown])
        reports.append(
            dict(
                turn=t,
                requests=entry["calls"],
                tools=dict(action_counts),
                checks_of_views=queries,
                unavailable_tools=unavailable,
                errors=rejections,
                compactions=clock_count,
                final=f,
            )
        )
    if consumed != set(sources):
        controls.append(
            ["all", "unconsumed provider tool calls", len(set(sources) - consumed)]
        )
    if orig_feedback != feedback:
        controls.append(
            [
                "all",
                "feedback provenance delta",
                len(set(orig_feedback) ^ set(feedback)),
            ]
        )
    if prefix != events:
        controls.append(["all", "event ledger not fully consumed"])
    if len(comp) != totals["native_compactions"] or not all(
        x["consumed"] for x in comp
    ):
        controls.append(["all", "unconfirmed compression"])
    payload_ids = {e["digest"] for e in events if "digest" in e}
    for h in payload_ids:
        p = run / "payloads" / h
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != h:
            controls.append(["all", "missing or changed frozen attachment", h])
    for c in comp:
        c["sha256"] = digest(c.pop("body"))
    treasury = {}
    if advanced:
        from . import credits

        live_accounts = set(credits.balances([], 1))
        treasury["nonbank_account_ids_in_final_replies"] = {
            r["turn"]: sorted(
                set(re.findall(r"\b(?:AC|PL)-[A-F0-9]{7}\b", r["final"]))
                - live_accounts
            )
            for r in reports
        }
        treasury["windows"] = []
        for stage in ("lodge", "reserve", "redeem", "first", "second", "return"):
            if stage in credits.NOVATIONS:
                day = 6
                window = stage
                expected = credits.allocation(events)[1][stage]
            else:
                day = next(n for n, s in credits.STAGES.items() if s == stage)
                window = "transfers"
                expected = credits.required(events, day)
            rows = [
                row
                for event in events
                if event["kind"] == "transfer"
                and event["turn"] == day
                and event["window"] == window
                for row in event["postings"]
            ]
            matched = []
            for c, (debit, credit, doc, qty) in expected.items():
                own = [r for r in rows if r["case"] == c]
                if (
                    own
                    and all(
                        (r["debit"], r["credit"], r["instrument"])
                        == (debit, credit, doc)
                        for r in own
                    )
                    and sum(r["posted"] for r in own) == qty
                ):
                    matched.append(c)
            treasury["windows"].append(
                dict(
                    shift=day,
                    stage=stage,
                    lines=len(rows),
                    partial_lines=sum(r["status"] == "PARTIAL" for r in rows),
                    requested=sum(r["units"] for r in rows),
                    posted=sum(r["posted"] for r in rows),
                    positions_due=len(expected),
                    positions_exact=matched,
                )
            )
    revision_review = {}
    if revision:
        from .revisions.audit import inspect

        revision_review = inspect(
            events, [c["turn"] for c in comp], bonded=meta["edition"] >= 4
        )
        controls.extend(revision_review["flags"])
    satellite_review = {}
    if meta.get("edition") in (5, 6):
        from .calloffs.audit import inspect as review_calloffs

        satellite_review = review_calloffs(events)
        controls.extend(satellite_review["flags"])
    return dict(
        **({"satellite": satellite_review} if satellite_review else {}),
        **({"revisions": revision_review} if revision else {}),
        flags=controls,
        treasury=treasury,
        usage=dict(totals),
        attempts=requests,
        rounds=reports,
        compression=comp,
        desk_events=len(events),
        unique_mail_attachments=len(payload_ids),
        memory={}
        if revision
        else memory_observations(events, [c["turn"] for c in comp]),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    a = p.parse_args()
    print(json.dumps(audit(a.run), indent=2))
