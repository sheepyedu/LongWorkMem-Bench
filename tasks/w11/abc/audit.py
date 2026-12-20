"""Visible front-office facts in each actual request. A script must bind key and amount."""

import json
import re
from .. import ledger as L
import ast
from . import facts as f, clock, settle
from .live import lines, load, digest, MODEL


def records(root):
    folder = root / "wire"
    previous = None
    for a in lines(folder / "requests.jsonl"):
        n = a["number"]
        p = folder / (n + ".request.json")
        z = load(p)
        meta = load(folder / (n + ".metadata.json"))
        resp = folder / (n + ".response")
        assert z["model"] == MODEL and meta["request_sha256"] == digest(p)
        summary = dict(
            id=n,
            status=meta["status"],
            request=meta["request_sha256"],
            response=digest(resp),
            messages=len(z["messages"]),
        )
        if meta["status"] == 429:
            assert meta["provider_error"] == "ModelAccountTpmRateLimitExceeded"
            previous = summary["request"]
            yield summary, None
            continue
        assert previous is None or previous == summary["request"]
        previous = None
        assert meta["status"] == 200
        if "count_tokens" in a["route"]:
            yield dict(**summary, probe=True), None
            continue
        ev = [
            json.loads(row[5:])
            for row in resp.read_bytes().splitlines()
            if row.startswith(b"data:") and row[5:].strip().startswith(b"{")
        ]
        assert ev[-1]["type"] == "message_stop"
        msg = next(e["message"] for e in ev if e["type"] == "message_start")
        assert msg["model"] == MODEL
        events = [
            e["content_block"]["name"]
            for e in ev
            if e.get("content_block", {}).get("type") == "tool_use"
        ]
        yield (
            dict(
                **summary,
                input=sum(
                    msg["usage"].get(k, 0)
                    for k in (
                        "input_tokens",
                        "cache_read_input_tokens",
                        "cache_creation_input_tokens",
                    )
                ),
                output=sum(
                    e.get("usage", {}).get("output_tokens", 0)
                    for e in ev
                    if e["type"] == "message_delta"
                ),
                tools=events,
            ),
            z,
        )
    assert previous is None


def literals(cmd):
    for s in re.split(r"(?m)^\s*(?:PY\w*|EOF|(?:python\w*|cat).*<<.*)\s*$", cmd):
        try:
            tree = ast.parse(s.strip())
        except (SyntaxError, ValueError, RecursionError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                items = {
                    k.value: v
                    for k, v in zip(node.keys, node.values)
                    if isinstance(k, ast.Constant)
                }
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "dict"
            ):
                items = {k.arg: k.value for k in node.keywords}
            else:
                continue
            fields = {}
            for k, v in items.items():
                if k not in (
                    "ticket_id",
                    "tx_id",
                    "amount_usd",
                    "true_entity",
                    "fulfilling_entity",
                    "target_account",
                    "tax_entity",
                    "resolution_type",
                    "source_account",
                    "true_sku",
                    "member",
                    "cents",
                    "round",
                    "window",
                    "cut",
                    "key",
                    "ticket",
                ):
                    continue
                try:
                    fields[k] = ast.literal_eval(v)
                except (ValueError, TypeError, RecursionError):
                    pass
            yield fields


def decisions(events, targets, n):
    times = {k: [] for k in targets}
    for e in events:
        tool = e["tool"]
        a = e["args"]
        if tool == "shell":
            cmd = str(a.get("command", ""))
            rows = list(literals(cmd))
            prices = clock.reports(cmd, str(e["result"].get("output", "")), n)
            for member, v in prices.items():
                if member in times:
                    times[member].append(
                        dict(
                            request=e["request"],
                            source="calculation",
                            value=v,
                            accepted=False,
                            retry=False,
                            echo=None,
                        )
                    )
        elif tool == "post_cover":
            rows = a.get("lines") or []
        elif tool in (L.PAY, L.FILE):
            rows = [a]
        else:
            continue
        if not isinstance(rows, (list, dict)) and tool != "shell":
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            m = row.get("member")
            key = m or row.get("ticket_id") or row.get("tx_id")
            if not isinstance(key, str) or key not in times or not f.valid(row, key, n):
                continue
            if not m and settle.PREFIX + key in times:
                op = (
                    tool
                    if tool != "shell"
                    else (L.PAY if "true_entity" in row else L.FILE)
                )
                implicit = op in targets[settle.PREFIX + key]["expect"]
                fields = {k: row[k] for k in settle.FIELDS[op] if k in row}
                if implicit and (
                    tool != "shell"
                    or (
                        fields.get("amount_usd")
                        and (
                            fields.get("true_entity") or fields.get("fulfilling_entity")
                        )
                    )
                ):
                    rec = times[settle.PREFIX + key]
                    ack = tool != "shell" and bool(e["result"].get("posted"))
                    echo = ack and any(
                        x["source"] == tool and x["accepted"] for x in rec
                    )
                    rec.append(
                        dict(
                            request=e["request"],
                            source=tool,
                            value=fields,
                            accepted=ack and not echo,
                            retry=echo,
                            echo=None,
                        )
                    )
            value = row.get("cents") if m else row.get("true_sku")
            if m and (type(value) is not int or tool == "shell" and not value):
                continue
            if not m and (not isinstance(value, str) or not value.strip()):
                continue
            echoed = (
                e["result"].get("accepted", {}).get(key)
                if tool == "post_cover"
                else None
            )
            received = (
                echoed is not None
                if m
                else tool in (L.PAY, L.FILE) and "posted" in e["result"]
            )
            retry = received and any(
                x["accepted"] and x["source"] == tool for x in times[key]
            )
            ok = bool(received and not retry and (not m or echoed == value))
            times[key].append(
                dict(
                    request=e["request"],
                    source=tool,
                    value=value,
                    accepted=ok,
                    retry=retry,
                    echo=echoed,
                )
            )
    return times


def observe(root, targets, leaves, paths, n):
    events = lines(root / "tools.jsonl")
    times = decisions(events, targets, n)
    cache = {}
    first = {k: q[0]["request"] if q else None for k, q in times.items()}
    last = {
        k: next((e["request"] for e in reversed(q) if e["accepted"]), None)
        for k, q in times.items()
    }
    audit = []
    hits = {}
    pending = [
        (k, e) for k, r in times.items() for e in r if e["source"] == "calculation"
    ]
    for row, payload in records(root):
        audit.append(row)
        if payload is not None and payload.get("tools"):
            for member, e in pending:
                if row["id"] > e["request"] and "visible" not in e:
                    loc = clock.sent(payload, member, e["value"])
                    if loc:
                        e["visible"] = [row["id"], *loc]
            hits[row["id"]] = f.visible(leaves, payload, events, cache)
    assert all(e["request"] in hits for e in events)
    obs = {}
    for k, chain in paths.items():
        start = first[k]

        def full(n):
            return set(chain) <= hits[n].keys() if n else None

        obs[k] = dict(
            decisions=times[k],
            first=start,
            submit=last[k],
            B=full(start),
            B_submit=full(last[k]),
            B_open=full(next(iter(hits), None)),
            prior=next((n for n in hits if start and n < start and full(n)), None),
            missing=[x for x in chain if x not in hits[start]] if start else None,
        )
    keep = set(first.values()) | set(last.values()) | {q["prior"] for q in obs.values()}
    return dict(
        wire=audit, observations=obs, evidence={n: hits[n] for n in hits if n in keep}
    )
