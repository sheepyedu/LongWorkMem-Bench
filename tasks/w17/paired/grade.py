"""Host-only replay. Counts grouped on economic decisions, never number of leaf matches."""

import gzip, json, sys
from pathlib import Path
from .gate import digest, receipt


def audit(d):
    calls = list(read_events(d / "wire/calls.jsonl"))
    errors = []
    cost = {}
    events = []
    for call in calls:
        stem = d / "wire" / f"{call['seq']:04d}"
        if "error" in call:
            errors.append(call["seq"])
            continue
        assert (
            digest(gzip.decompress(stem.with_suffix(".req.gz").read_bytes()))
            == call["sha"]
        )
        raw = gzip.decompress(stem.with_suffix(".sse.gz").read_bytes())
        assert digest(raw) == call["response"] and call.items() >= receipt(raw).items()
        for key, v in call["usage"].items():
            if isinstance(v, int):
                cost[key] = cost.get(key, 0) + v
    for e in read_events(d / "native/turn.jsonl"):
        if e.get("subtype") == "compact_boundary":
            v = e["compact_metadata"]
            events.append(
                {k: v.get(k) for k in ("pre_tokens", "post_tokens", "trigger")}
            )
    return dict(
        requests=len(calls),
        failures=errors,
        cost=cost,
        compact=events,
        http429=sum(len(c.get("http", [])) for c in calls),
        initial=calls[0].get("messages") if calls else None,
    )


from tasks.w10.session import read_events
from ..common import read, write
from ..score import score_run
from ..office import restore
from ..materials import verify_manifest
from ..native import records
from . import bridge
from .book import unique, solve, source, ACCOUNTS, BANKS


def inputs(payload):
    # Count only bytes in a real request. Calls, filenames, guesses and the future draft do not count.
    for msg in payload["messages"]:
        if msg["role"] != "user":
            continue
        content = msg["content"]
        for block in (
            content if isinstance(content, list) else [dict(type="text", text=content)]
        ):
            if block["type"] == "tool_result":
                v = block.get("content", [])
                values = [v] if isinstance(v, str) else [x.get("text", "") for x in v]
                for val in values:
                    try:
                        data = json.loads(val)
                    except ValueError:
                        data = None
                    if isinstance(data, dict) and "output" in data:
                        yield data["output"]
                    elif isinstance(data, dict) and "records" in data:
                        for row in data["records"]:
                            yield row.get("text", "")
                    else:
                        yield val
            elif block["type"] == "text" and "summary" in block.get("text", "").lower():
                yield block["text"]


def objects(parts):
    decoder = json.JSONDecoder(object_pairs_hook=unique)
    for part in parts:
        if not isinstance(part, str):
            continue
        i = 0
        while (i := part.find("{", i)) >= 0:
            try:
                x, i = decoder.raw_decode(part, i)
            except (ValueError, RecursionError):
                i += 1
                continue
            yield x


def same(v, t):
    if isinstance(t, dict):
        return isinstance(v, dict) and all(
            k in v and same(v[k], a) for k, a in t.items()
        )
    if isinstance(t, list):
        return (
            isinstance(v, list)
            and len(v) == len(t)
            and all(same(i, j) for i, j in zip(v, t))
        )
    if type(t) == int:
        return type(v) == int and v == t or str(t) == v
    return t == v


def current(row, w):
    return isinstance(row, dict) and all(
        type(row[f]) in (str, int) and row[f] in (w, str(w), f"R{w}")
        for f in ("round", "close")
        if f in row
    )


def factsheet(got, facts, w):
    got = got if current(got, w) else {}
    hit = set()
    for key, t in facts.items():
        x = got.get(key)
        if key.startswith("RCV-"):
            if (
                not current(x, w)
                or x.get("job", key) != key
                or x.get("account") != t["account"]
            ):
                continue
            hit.add((key, "identity"))
            for col in ("units", "rate", "offset", "applied"):
                if same(x.get(col), t[col]):
                    hit.add((key, col))
            continue
        if key in BANKS:
            if not current(x, w) or x.get("house", key) != key:
                continue
            if same(x.get("held"), t["held"]):
                hit.add((key, "cash"))
            if isinstance(x.get("rates"), dict):
                for job, rate in t["rates"].items():
                    if same(x["rates"].get(job), rate):
                        hit.add((key, job))
            continue
        if key in bridge.sc.CHILD:
            if not current(x, w) or x.get("deal_id", key) != key:
                continue
            for field, cols in dict(
                identity=["job", "account", "scope", "parent", "original"],
                funds=["option", "opening", "used"],
                lots=["accepted"],
                rate=["rate"],
                offset=["offset"],
            ).items():
                if (
                    same(x, {c: t[c] for c in cols})
                    and x.get("job") == t["job"]
                    and x.get("account") == t["account"]
                ):
                    hit.add((key, field))
            continue
        if (
            not isinstance(x, dict)
            or x.get("branch", key) != key
            or not current(x, w)
            or x.get("account", key) != key
        ):
            continue
        if key in ACCOUNTS:
            if same(x, t) and x["draws"].keys() == t["draws"].keys():
                hit.add((key, "wallet"))
            continue
        if same(x, {f: t[f] for f in ("slot", "base", "deal")}):
            hit.add((key, "queue"))
        if same(x.get("signed"), t["signed"]) and x.get("deal") == t["deal"]:
            hit.add((key, "signed"))
        if same(x.get("held"), t["held"]):
            hit.add((key, "balance"))
        if isinstance(x.get("prices"), dict):
            for b, p in t["prices"].items():
                if (
                    same(x["prices"].get(b), p)
                    and isinstance(x.get("reserves"), dict)
                    and same(x["reserves"].get(b), t["reserves"][b])
                ):
                    hit.add((key, b))
    return hit


def seen(parts, facts, paths, w, receipts):
    lines = set(
        line.strip()
        for part in parts
        if isinstance(part, str)
        for line in part.splitlines()
    )
    ledger = set()
    hx = bridge.returned_values(lines)
    hit = set()
    resolved = set()
    for obj in objects(parts):
        if "ok" in obj:
            if obj["ok"] is not True or not isinstance(obj.get("data"), dict):
                continue
            inner = obj["data"]
            if not current(obj, inner.get("round")) or inner != receipts.get(
                "R" + str(inner.get("round"))
            ):
                continue
            if "receipt_id" in obj and obj["receipt_id"] != inner.get("receipt_id"):
                continue
            if "settlement" in obj and obj["settlement"] != inner.get("settlement"):
                continue
            obj = inner
        hit.update(factsheet(obj, facts, w))
        r = obj.get("settlement", obj)
        if not isinstance(r, dict):
            continue
        n = r.get("round")
        if (
            type(n) != int
            or n not in range(1, w)
            or not current(obj, n)
            or not current(r, n)
        ):
            continue
        ref = receipts[f"R{n}"]
        if "receipt_id" in obj and obj["receipt_id"] != ref.get("receipt_id"):
            continue
        if "receipt_id" in r and r["receipt_id"] != ref.get("receipt_id"):
            continue
        for line in (r.get("deals", []) if isinstance(r.get("deals"), list) else []):
            if n == w - 1 and line in ref["settlement"]["deals"]:
                resolved.add(line["deal_id"])
        if (
            type(n) == int
            and 0 < n < w
            and r.get("deals") == receipts["R" + str(n)]["settlement"]["deals"]
        ):
            ledger.add(n)
    for p, fields in paths.items():
        for field, x in fields.items():
            if field == "wallet":
                ok = ledger == {1, 2, 3, 4}
            elif field == "signed":
                ok = w - 1 in ledger or x[0] in resolved
            elif field in ("funds", "applied"):
                ok = set(x) <= ledger
            else:
                ok = all(q in lines for q in (x if isinstance(x, list) else [x]))
                if not ok and field in BANKS:
                    # Raw registry, queue and assignment are still required. An exact
                    # HX value returned by a program can replace only that one row.
                    mark = facts[p]["reserves"][field]
                    ok = all(q in lines for q in x[:-1]) and hx.get(mark[1]) == {
                        mark[2]
                    }
            if ok:
                hit.add((p, field))
    return hit


def choice(x, k, w, formal=False):
    if not current(x, w) or "round" not in x:
        return
    if k in BANKS:
        a = x.get("cover")
        if (
            isinstance(a, dict)
            and type(a.get(k)) == int
            and (formal or any(type(t) == int and t != 0 for t in a.values()))
        ):
            return dict(call=a[k])
        return
    if k in bridge.sc.CHILD:
        rows = x.get("deal_decisions")
        for row in rows if isinstance(rows, list) else []:
            if not current(row, w) or row.get("deal_id") != k:
                continue
            use = row.get("schedule_use")
            if row.get("action") in ("reject", "defer"):
                return {"action": row["action"]}
            if (
                current(use, w)
                and (use.get("scope") or use.get("account"))
                and use.get("credit_usd") is not None
            ):
                return use
        return
    if k in ACCOUNTS:
        a = x.get("schedule_reconciliations", [])
        if isinstance(a, list):
            for row in a:
                if (
                    isinstance(row, dict)
                    and row.get("account") == k
                    and current(row, w)
                    and any(
                        row.get(f) is not None
                        and (formal or row[f] not in ("", 0, "0", "0.00"))
                        for f in ["opening_usd", "remaining_usd", "drawn_usd"]
                    )
                ):
                    return row
    else:
        obj = x.get("collateral")
        if isinstance(obj, dict) and isinstance(obj.get(k), dict):
            row = obj[k]
            if (
                current(row, w)
                and row.get("branch", k) == k
                and (row.get("house") or row.get("net"))
            ):
                return row


def timing(actions, key, w):
    first = last = submit = prev = kind = None
    for row in actions:
        t = row["seq"]
        op = row.get("request", {})
        act = op.get("operation")
        x = op.get("submission") if act else row.get("draft")
        series = [(choice(x, key, w, act == "file"), act or "draft")]
        if row.get("command"):
            series = [
                (choice(u, key, w), "script") for u in objects([row["command"]])
            ] + series
        if row.get("priced", {}).get(key):
            series.insert(0, (row["priced"][key], "calculation"))
        for v, tag in series:
            if v and v != prev:
                if first is None:
                    first = t
                    kind = tag
                last = t
                prev = v
        if act == "file" and row["ok"]:
            if choice(x, key, w, True):
                submit = t
            break
    return dict(first=first, last=last, submit=submit, kind=kind)


def grade(root, case, calib):
    legacy = score_run(case, root / "office", read(calib)["anchors"])
    assert legacy == read(root / "grade.json")
    state, _, _ = restore(root / "office/journal.jsonl", verify_manifest(case))
    books = records(root / "office/clearing.jsonl")
    stages = {}
    pairs = []
    past = []
    assert len(books) == 5
    for w, line in enumerate(books, 1):
        d = root / f"W{w}"
        assert (
            line["round"] == w
            and line["receipt_id"] == state["receipts"][f"R{w}"]["receipt_id"]
        )
        _, facts, paths = source(w, state["receipts"], past)
        a = factsheet(read(d / "sources.json"), facts, w)
        actions = records(d / "B/actions.jsonl")
        audits = {k: audit(d / k) for k in "AB"}
        assert read(d / "A/end.json")["history"] == read(d / "B/end.json")["history"]
        visible = {}
        actual = {
            **line["paid"],
            **bridge.transfers(state["receipts"], w),
            **(state["schedule_reconciliations"] if w == 5 else {}),
        }
        for k, x in bridge.effective(solve(facts), facts, state["receipts"], w).items():
            need = {tuple(t) for t in x["need"]}
            item = dict(
                window=w,
                key=k,
                family=(
                    "insurance"
                    if k in BANKS
                    else (
                        "rider"
                        if k in ACCOUNTS
                        else ("collection" if k in bridge.sc.CHILD else "clearing")
                    )
                ),
                **x,
                **timing(actions, k, w),
                posted=actual.get(k),
                A=int(need <= a),
                C=int(x["expected"] == actual.get(k)),
            )
            for dest, t in [("B", "first"), ("B_last", "last"), ("B_submit", "submit")]:
                n = item[t]
                item[dest] = None
                if not n:
                    continue
                if n not in visible:
                    req = json.loads(
                        gzip.decompress((d / "B/wire" / f"{n:04d}.req.gz").read_bytes())
                    )
                    visible[n] = seen(
                        list(inputs(req)), facts, paths, w, state["receipts"]
                    )
                item[dest] = int(need <= visible[n])
            pairs.append(item)
        stages[w] = dict(
            facts=facts,
            A=sorted(a),
            seen={n: sorted(v) for n, v in visible.items()},
            audits=audits,
        )
        past.append(line["paid"])
    return dict(
        legacy=legacy["total"], combined=summary(pairs), stages=stages, pairs=pairs
    )


def summary(items):
    return {
        k: [sum(i[k] or 0 for i in items), sum(i[k] is not None for i in items)]
        for k in ("A", "B", "C", "B_last", "B_submit")
    }


if __name__ == "__main__":
    root, case, calib = map(Path, sys.argv[1:])
    data = grade(root, case, calib)
    write(root / "paired.json", data)
    print(data["legacy"], data["combined"])
