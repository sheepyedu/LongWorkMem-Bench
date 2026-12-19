"""Visible front-office facts in each actual request. A script must bind key and amount."""

import json
import re
import ast
from . import facts as f
from .bond import money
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


def literal_decisions(command, split=False):
    # Parse literal objects in scripts, never execute any submitted code on the host.
    for text in re.split(r"(?m)^\s*(?:PY\w*|EOF|(?:python\w*|cat).*<<.*)\s*$", command):
        try:
            tree = ast.parse(text.strip())
        except (SyntaxError, RecursionError, ValueError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                pair = zip(node.keys, node.values)
                values = {k.value: v for k, v in pair if isinstance(k, ast.Constant)}
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "dict"
            ):
                values = {k.arg: k.value for k in node.keywords}
            else:
                continue
            if split:
                try:
                    owner = str(ast.literal_eval(values["shipment_id"])).upper()
                    cash = money(ast.literal_eval(values["program_duty_usd"]))
                    debit = money(ast.literal_eval(values["reserve_draw_usd"]))
                except (KeyError, ValueError, TypeError, RecursionError):
                    continue
                if cash or debit:
                    yield "DC-" + owner, cash, debit
                continue
            for key, field in [
                ("bank", "adjustment_usd"),
                ("shipment_id", "opening_reserve_usd"),
            ]:
                if key in values and field in values:
                    try:
                        name = ast.literal_eval(values[key])
                        amt = money(ast.literal_eval(values[field]))
                    except (ValueError, TypeError, RecursionError):
                        continue
                    yield str(name).strip().upper(), amt


def decisions(events, targets):
    history = {k: [] for k in targets}
    for e in events:
        a = e["args"]
        rows = []
        if e["tool"] == "post_margin":
            if isinstance(a.get("lines"), list):
                rows = [
                    (r.get("bank"), r.get("adjustment_usd"))
                    for r in a["lines"]
                    if isinstance(r, dict)
                ]
        if e["tool"] == "file_entry":
            rows = [(a.get("shipment_id"), a.get("opening_reserve_usd"))]
            dc = "DC-" + str(a.get("shipment_id", "")).strip().upper()
            if dc in targets:
                try:
                    amount = money(a.get("program_duty_usd"))
                    draw = money(a.get("reserve_draw_usd"))
                except ValueError:
                    pass
                else:
                    history[dc].append(
                        dict(
                            source=e["tool"],
                            request=e["request"],
                            cents=amount,
                            draw=draw,
                        )
                    )
        for k, v in rows:
            k = str(k).strip().upper()
            if k not in history:
                continue
            try:
                amount = money(v)
            except ValueError:
                continue
            history[k].append(
                dict(source=e["tool"], request=e["request"], cents=amount)
            )
        if e["tool"] == "shell":
            if any(k.startswith("DC-") for k in history):
                for key, amount, debit in literal_decisions(
                    str(a.get("command", "")), True
                ):
                    if key in history:
                        history[key].append(
                            dict(
                                source="literal",
                                request=e["request"],
                                cents=amount,
                                draw=debit,
                            )
                        )
            for key, amount in literal_decisions(str(a.get("command", ""))):
                if key in history:
                    history[key].append(
                        dict(source="literal", request=e["request"], cents=amount)
                    )
    return history


def observe(root, targets, leaves, paths):
    events = lines(root / "tools.jsonl")
    times = decisions(events, targets)
    first = {k: q[0]["request"] if q else None for k, q in times.items()}
    last = {
        k: next((e["request"] for e in reversed(q) if e["source"] != "literal"), None)
        for k, q in times.items()
    }
    audit = []
    hits = {}
    for row, payload in records(root):
        audit.append(row)
        if payload is not None and payload.get("tools"):
            hits[row["id"]] = f.visible(
                leaves, payload, next(iter(targets.values())).get("revision", 1)
            )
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
