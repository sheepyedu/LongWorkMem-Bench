"""Review all nine Claude streams, actual provider bodies, signed packets and both cash books."""

import argparse, json, re
from collections import Counter, defaultdict, deque
from pathlib import Path
from tasks.w9.v41.claude import ALLOWED, PRIVATE, guard, MODEL
from tasks.w9.v41.score import grade
from tasks.w9.v41.edition import normalize_order, explain_receipt
from tasks.w9.v3.ledger import money, public
from tasks.w9.v3.reader import Evidence
from tasks.w9.v3.docket import hearing
from tasks.w9.v3.trade import ENTRY, original_deposits, due
from tasks.w9.v4.reconcile import primary
from tasks.w9.flow import save


def key(v):
    return json.dumps(v, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def lines(p):
    return (json.loads(s) for s in p.open() if s.strip())


def review(run):
    meta = read(run / "manifest.json")
    g = grade(run)
    if g != read(run / "grade.json"):
        raise ValueError("Frozen grade does not replay")
    actions = list(lines(run / "trace/actions.jsonl"))
    if [a["seq"] for a in actions] != list(range(1, len(actions) + 1)):
        raise ValueError("Business journal gap.")
    usage = Counter()
    windows = []
    transport = []
    issues = []
    differences = []
    lengths = []
    ignored = []
    unverified = []
    ids = set()
    known = set()
    seen_in_office = set()
    reference_pattern = re.compile(r"\b(?:FC|EN|RC)-[A-F0-9]{5}-[A-F0-9]{9}\b")
    previous = [[], []]
    evidence = Evidence()
    rights = {}
    parcel_audit = Counter()
    for t in range(1, 10):
        snap = run / "snapshots" / f"{t:02}"
        bank, port, corp = [
            read(snap / file)
            for file in ("clearing.json", "trade.json", "actions.json")
        ]
        if (
            bank[: len(previous[0])] != previous[0]
            or port[: len(previous[1])] != previous[1]
        ):
            raise ValueError("Historical bank entries changed")
        expected = {
            "clearing/" + e["reference"]: e["bank_usd"] for e in bank if e["bank_usd"]
        }
        expected.update({e["receipt"]: money(e) for e in port if money(e)})
        if expected != {
            a["receipt"]: a["usd"] for a in corp if a["tool"] == "customs_cash"
        }:
            raise ValueError("Two-register cash tie failed")
        evidence.load(run / "work" / ("input" if t == 1 else f"inbox/R{t:02}"), t)
        for fam, desk in evidence.hearings.items():
            if desk == t:
                evidence.testimony(fam, hearing(fam))
        for e in port[len(previous[1]) :]:
            kind = e["kind"]
            fam = e.get("family")
            if kind == "petition" and e["valid"]:
                rights[fam] = dict(filed=t, served=99)
            elif kind == "service" and e["valid"]:
                rights[fam]["served"] = t
            elif kind == "election" and e["valid"]:
                rights[fam]["elected"] = t
            elif kind in ("confirm", "clear"):
                en = e["entry"]
                st = rights.get(fam)
                calculated = evidence.lines(en, st, t, deposits=kind == "confirm")
                statutory = (
                    original_deposits(ENTRY[en])
                    if kind == "confirm"
                    else due(ENTRY[en], st, t)
                )
                if calculated != statutory:
                    raise ValueError("Public evidence and tariff disagree on " + en)
                parcel_audit[kind + "_checked"] += len(calculated)
                parcel_audit[kind + "_exact"] += sum(
                    e["lots"].get(pk) == v for pk, v in calculated.items()
                )
        native = {}
        returns = {}
        comp = 0
        num = 0
        last = None
        inits = 0
        for num, row in enumerate(lines(run / "trace" / f"turn-{t}.jsonl"), 1):
            if row.get("session_id", meta["thread"]) != meta["thread"]:
                raise ValueError("Foreign native session.")
            if row.get("subtype") == "init":
                inits += 1
                if set(row["tools"]) != ALLOWED:
                    raise ValueError("Unapproved native tools.")
            if row.get("subtype") == "compact_boundary":
                comp += 1
            if row.get("type") == "result":
                last = row
            if row.get("type") not in ("assistant", "user"):
                continue
            for block in row.get("message", {}).get("content", []):
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    if block["name"] not in ALLOWED or block["id"] in native:
                        raise ValueError("Unknown or duplicate native tool.")
                    native[block["id"]] = (
                        block["name"].removeprefix("mcp__table__"),
                        block["input"],
                    )
                if block.get("type") == "tool_result":
                    returns[block["tool_use_id"]] = block
        if (
            inits != 1
            or set(returns) != set(native)
            or not last
            or last.get("is_error")
        ):
            raise ValueError("Incomplete turn")
        buckets = defaultdict(deque)
        for call, (tool, args) in native.items():
            buckets[tool, key(args)].append(call)
        arrive = [a for a in actions if a["desk"] == t]
        bc = {e["reference"]: e for e in bank}
        pc = {e["receipt"]: e for e in port}
        business = Counter()
        rows_seen = 0
        for a in arrive:
            tool = a["tool"]
            v = a["result"]
            if tool in ("customs_watch", "customs_hearing", "read_stream"):
                seen_in_office.update(reference_pattern.findall(key(v)))
            if any(marker in key(v) for marker in PRIVATE):
                raise ValueError("Host-only material in a tool return")
            tok = buckets[tool, key(a["args"])]
            if not tok:
                raise ValueError("Host action absent from native trace")
            bid = tok.popleft()
            block = returns[bid]
            txt = block.get("content")
            if isinstance(txt, list):
                txt = "\n".join(x.get("text", "") for x in txt if isinstance(x, dict))
            try:
                decoded = json.loads(txt)
            except (ValueError, TypeError):
                decoded = txt
            if decoded != v:
                differences.append(
                    dict(
                        desk=t,
                        seq=a["seq"],
                        tool=tool,
                        visible_chars=len(str(txt)),
                        host_chars=len(key(v)),
                        preview=str(txt)[:130],
                    )
                )
            if isinstance(v, dict) and (
                "error" in v or type(v.get("status")) is int and v["status"] != 0
            ):
                issues.append(
                    dict(desk=t, seq=a["seq"], tool=tool, detail=str(v)[:250])
                )
            if tool not in ("clearing_file", "customs_file") or not isinstance(v, list):
                continue
            packet_file = run / "bank-packets" / f"{a['seq']:05}.json"
            if meta["edition"] == "northstar-restricted-en-4.1.2":
                from tasks.w9.v4.forms import read_form

                packet = read_form(packet_file.read_text(encoding="utf-8-sig"))
            else:
                packet = read(packet_file)
            if not isinstance(packet, list) or len(packet) != len(v):
                raise ValueError("Incorrect captured packet.")
            rows_seen += len(v)
            for n, (order, row) in enumerate(zip(packet, v), 1):
                if (
                    row.get("error")
                    or row.get("kind") == "remedy_held"
                    or row.get("status")
                    in (
                        "remanded",
                        "held for counter-signature",
                        "held for amount review",
                    )
                ):
                    business[
                        str(row.get("status") or row.get("kind") or row.get("error"))
                    ] += 1
                if row.get("receipt") and meta["edition"] in (
                    "northstar-restricted-en-4.1.1",
                    "northstar-restricted-en-4.1.2",
                ):
                    order = normalize_order(order)
                if tool == "clearing_file" and row.get("receipt"):
                    e = row["receipt"]
                    if e != bc[e["reference"]]:
                        raise ValueError("Unbacked clearing receipt")
                    if e.get("order") != order and not e["reference"].startswith(
                        "standing/"
                    ):
                        raise ValueError("Different order in clearing receipt")
                if tool == "customs_file" and row.get("receipt"):
                    e = pc[row["receipt"]]
                    form = public(e)
                    if meta["edition"] in (
                        "northstar-restricted-en-4.1.1",
                        "northstar-restricted-en-4.1.2",
                    ):
                        form = explain_receipt(form)
                    if e["payload"] != order or form != row:
                        raise ValueError("Incorrect signed customs payload.")
        for (tool, args), queue in buckets.items():
            for call in queue:
                unverified.append(
                    dict(
                        desk=t,
                        tool=tool,
                        call=call,
                        result=str(returns[call].get("content"))[:180],
                    )
                )
        w = meta["turns"][t - 1]
        wire_calls = {}
        u = Counter()
        peak = 0
        for n in range(w["first_request"], w["last_request"] + 1):
            d = read(run / "trace" / f"api-{n:04}.json")
            if d["n"] != n or d["turn"] != t:
                raise ValueError("Provider batch mismatch")
            if "request" in d:
                guard(key(d["request"]).encode())
            if "response" not in d:
                transport.append(
                    dict(n=n, t=t, error=d.get("error"), status=d.get("status"))
                )
                continue
            r = d["response"]
            if r["model"] != MODEL:
                raise ValueError("Upstream model substitution")
            if r["id"] in ids:
                raise ValueError("Duplicate completion ID")
            ids.add(r["id"])
            k = r["usage"]
            u.update(
                prompt=k["prompt_tokens"],
                output=k["completion_tokens"],
                cached=k.get("prompt_tokens_details", {}).get("cached_tokens", 0),
                total=k["total_tokens"],
            )
            peak = max(peak, k["prompt_tokens"])
            c = r["choices"][0]
            if c["finish_reason"] == "length":
                lengths.append(n)
            if d.get("status") != 200:
                transport.append(
                    dict(n=n, t=t, error=d.get("failure_kind"), status=d.get("status"))
                )
            for tc in c.get("message", {}).get("tool_calls") or []:
                try:
                    wire_calls[tc["id"]] = (
                        tc["function"]["name"].removeprefix("mcp__table__"),
                        json.loads(tc["function"]["arguments"]),
                    )
                except ValueError:
                    ignored.append(dict(n=n, reason="invalid provider arguments"))
        unmatched = {k for k, v in native.items() if wire_calls.get(k) != v}
        if unmatched:
            raise ValueError(
                "Native tool arguments differ from their provider replies: "
                + str(unmatched)[:200]
            )
        extra = [k for k in wire_calls if k not in native]
        if extra:
            ignored.append(dict(t=t, reason="provider tool not executed", calls=extra))
        acc = Counter(e["op"] for e in bank[len(previous[0]) :])
        trade = Counter(e["kind"] for e in port[len(previous[1]) :])
        previous = [bank, port]
        known.update(e.get("case", "") for e in bank)
        known.update(e.get("entry", "") for e in port)
        known.update(primary(run / "work", t)["Forward clearance master"])
        known.update(pc)
        known.update(e.get("receipt", "") for e in corp)
        answer = (run / "trace" / f"answer-{t}.txt").read_text()
        if answer != last.get("result", ""):
            raise ValueError("Handover differs from native result")
        references = re.findall(r"\b(?:FC|EN|RC)-[A-F0-9]{5}-[A-F0-9]{9}\b", answer)
        windows.append(
            dict(
                desk=t,
                events=num,
                requests=w["last_request"] - w["first_request"] + 1,
                native_calls=len(native),
                actions=len(arrive),
                usage=u,
                peak_input=peak,
                compactions=comp,
                packet_rows=rows_seen,
                business_exceptions=business,
                bank=acc,
                customs=trade,
                unmatched_answer_references=sorted(
                    set(references) - known - seen_in_office
                ),
                public_only_answer_references=sorted(
                    (set(references) - known) & seen_in_office
                ),
            )
        )
        usage.update(u)
    usage["compactions"] = sum(x["compactions"] for x in windows)
    return dict(
        score=g["total"],
        parcels=parcel_audit,
        groups=g["groups"],
        metrics=g["metrics"],
        windows=windows,
        usage=usage,
        peak_input=max(x["peak_input"] for x in windows),
        requests=sum(x["requests"] for x in windows),
        native_events=sum(x["events"] for x in windows),
        business_calls=len(actions),
        packet_rows=sum(x["packet_rows"] for x in windows),
        technical_actions=issues,
        client_result_differences=differences,
        native_calls_without_host_action=unverified,
        transport_exceptions=transport,
        length_stops=lengths,
        unexecuted_provider_calls=ignored,
        checked_source_markers=list(PRIVATE),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    result = review(args.run)
    if args.out:
        save(args.out, result)
    else:
        print(json.dumps(result, indent=2))
