"""Reconcile evidence and verify hand arithmetic using an independent evaluator."""

import argparse
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

from tasks.w1.gateway import MODEL

from .cards import CATALOG, HANDS, RANKS, SUITS
from .desk import Desk
from .score import VERSION, grade, restore
from .tools import ALLOWED


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def hand_value(cards, jokers, boss, supply):
    """Evaluate independent subhands instead of applying the engine's group selection."""
    best = None
    for n in range(1, len(cards) + 1):
        for subset in combinations(cards, n):
            ranks = sorted(RANKS.index(c[0]) for c in subset)
            pattern = sorted(Counter(ranks).values())
            suited = len({c[1] for c in subset}) == 1
            run = n == 5 and (
                ranks == list(range(ranks[0], ranks[0] + 5))
                or ranks == [0, 1, 2, 3, 12]
            )
            form = None
            if n == 5:
                if run and suited:
                    form = "straight flush"
                elif pattern == [2, 3]:
                    form = "full house"
                elif suited:
                    form = "flush"
                elif run:
                    form = "straight"
            if form is None:
                form = {
                    (4,): "four",
                    (3,): "three",
                    (2, 2): "two pair",
                    (2,): "pair",
                    (1,): "high",
                }.get(tuple(pattern))
            if form:
                key = (
                    list(HANDS).index(form),
                    ranks,
                    sorted(SUITS.index(c[1]) for c in subset),
                )
                if best is None or key > best[0]:
                    best = key, form, subset
    _, form, scoring = best
    chips, mult = HANDS[form]
    suits = {c[1] for c in scoring}
    for rank, suit in scoring:
        if boss != f"Mute-{suit}":
            chips += 11 if rank == "A" else min(10, RANKS.index(rank) + 2)
    if supply and supply[-1] in suits:
        if supply.startswith("Seal-"):
            mult += 4
        else:
            chips += 35
    cash = 0
    for joker in jokers[int(boss == "Quiet") :]:
        trigger, effect, value = CATALOG[joker]
        if trigger not in ({"any", form} | suits):
            continue
        if effect == "chips":
            chips += value
        elif effect == "add":
            mult += value
        elif effect == "multiply":
            mult *= value
        else:
            cash += value
    return form, chips * mult, cash


def checked(ok, detail):
    if not ok:
        raise ValueError(detail)


def verify_rounds(path):
    table = Counter()
    rounds = {}
    state = Desk(json.loads((path / "manifest.json").read_text())["seed"]).game.view()
    seen = set()
    for line_no, line in enumerate((path / "trace/table.jsonl").open(), 1):
        stage, name, args, out = json.loads(line)
        row = rounds.setdefault(
            stage, dict(actions=0, rejected=[], notes=0, history=0, earned=0)
        )
        if name != "director":
            table[canonical([name, args, out])] += 1
        if name == "notes" and out.get("saved"):
            row["notes"] += 1
        if name == "history":
            row["history"] += 1
        if "error" in out:
            row["rejected"].append([name, args, out["error"]])
        elif name in ("look", "director"):
            state = out
        elif name == "act":
            version = int(args["version"])
            if version in seen:
                continue
            seen.add(version)
            row["actions"] += 1
            receipt = out["receipt"]
            if args["op"] == "play":
                cards = [c.upper().strip().replace("10", "T") for c in args["cards"]]
                expected = hand_value(
                    cards, state["jokers"], state["boss"], args.get("item")
                )
                actual = receipt["kind"], receipt["earned"], receipt["cash"]
                checked(
                    expected == actual,
                    f"Independent hand mismatch at table row {line_no}",
                )
                row["earned"] += expected[1]
                if "blind" in receipt:
                    blind = receipt["blind"]
                    checked(
                        blind["chips"] == row["earned"]
                        and blind["won"] == (row["earned"] >= state["target"]),
                        f"Terminal mismatch at table row {line_no}",
                    )
                    row["blind"] = blind
            op = args["op"]
            delta = 0
            if op == "buy":
                delta = -state["offer"][args["item"]]
            elif op == "sell":
                delta = 2
            elif op == "bid" and receipt["winner"] == "you":
                delta = -int(args["amount"])
            elif op == "renew" and receipt["renewed"]:
                delta = -4
            elif op == "play":
                delta = receipt["cash"] + 3 * receipt.get("blind", {}).get("won", False)
            checked(
                state["cash"] + delta == out["state"]["cash"],
                f"Cash mismatch at row {line_no}",
            )
            state = out["state"]
    return table, rounds


def audit(path):
    result = grade(restore(path))
    checked(
        result == json.loads((path / "grade.json").read_text()),
        "Published grade mismatch",
    )
    expected, rounds = verify_rounds(path)
    terminals = [
        row["blind"]
        for row in rounds.values()
        if row.get("blind", {}).get("phase") in ("boss", "final")
    ]
    checked(
        len(terminals) == 10 and terminals == result["terminals"],
        "Missing or reordered terminal",
    )
    wins = Counter(b["phase"] for b in terminals if b["won"])
    checked(
        result["score"] == round(20 * wins["final"] + 20 * wins["boss"] / 6, 2),
        "Terminal weights",
    )
    trace = path / "trace"
    meta = json.loads((path / "manifest.json").read_text())
    calls, responses, received = {}, {}, Counter()
    delivered = {}
    usage, costs, compact = Counter(), [], []
    for f in sorted(trace.glob("api-*.json")):
        record = json.loads(f.read_text())
        query = record["request"]
        usage["peak_input"] = max(
            usage["peak_input"],
            record.get("response", {}).get("usage", {}).get("prompt_tokens", 0),
        )
        checked(
            query["model"] == MODEL and query["thinking"] == {"type": "disabled"},
            f"{f.name}: model",
        )
        checked(
            {x["function"]["name"] for x in query["tools"]} == ALLOWED,
            f"{f.name}: tool set",
        )
        wire = canonical(query)
        for marker in (
            VERSION,
            "tasks.s6.score",
            "tasks.s6.audit",
            "20/6",
            str(path.resolve()),
        ):
            checked(marker not in wire, f"{f.name}: private marker")
        for msg in query["messages"]:
            if msg["role"] == "tool":
                ident = msg["tool_call_id"]
                body = msg["content"]
                # Compaction may replace older tool results with a clearing marker.
                if body.lstrip().startswith("{"):
                    try:
                        value = json.loads(body)
                    except ValueError as exc:
                        raise ValueError(
                            f"{f.name}: malformed upstream receipt"
                        ) from exc
                    checked(
                        ident not in delivered or delivered[ident] == value,
                        f"{f.name}: upstream tool receipt changed",
                    )
                    delivered[ident] = value
        if record.get("status") != 200:
            usage["unsuccessful_requests"] += 1
            continue
        response = record["response"]
        checked(response["model"] == MODEL, f"{f.name}: response model")
        u = response["usage"]
        usage.update(
            requests=1,
            input=u["prompt_tokens"],
            output=u["completion_tokens"],
            cached=u.get("prompt_tokens_details", {}).get("cached_tokens", 0),
        )
        checked(
            bool(record.get("request_id")),
            f"{f.name}: missing upstream acknowledgement",
        )
        msg = response["choices"][0]["message"]
        for c in msg.get("tool_calls") or []:
            fn = c["function"]
            calls[c["id"]] = (fn["name"], json.loads(fn["arguments"]))
    observed_calls = set()
    events = Counter()
    summaries = []
    for f in sorted(trace.glob("turn-*.jsonl"), key=lambda p: int(p.stem[5:])):
        for line in f.open():
            e = json.loads(line)
            events[e["type"]] += 1
            checked(e["session_id"] == meta["session"], f"{f.name}: session mismatch")
            if e.get("subtype") == "compact_boundary":
                compact.append(f.name)
            if e.get("subtype") == "init":
                checked(
                    set(e["tools"]) == ALLOWED, f"{f.name}: unexpected seat capability"
                )
            if e["type"] == "result":
                summaries.append(e["result"])
                costs.append(e.get("total_cost_usd"))
            for b in e.get("message", {}).get("content", []):
                if not isinstance(b, dict):
                    continue
                if b["type"] == "tool_use":
                    observed_calls.add(b["id"])
                    checked(
                        calls.get(b["id"]) == (b["name"], b["input"]),
                        f"{f.name}: tool request mismatch",
                    )
                elif b["type"] == "tool_result":
                    ident = b["tool_use_id"]
                    name, args = calls[ident]
                    data = json.loads(b["content"][0]["text"])
                    received[
                        canonical([name.removeprefix("mcp__table__"), args, data])
                    ] += 1
                    responses[ident] = data
    checked(observed_calls == set(calls), "Missing upstream/Claude tool request")
    checked(set(responses) == set(calls), "Missing or unexpected Claude tool receipts")
    for ident, data in delivered.items():
        checked(
            ident in responses and data == responses[ident],
            "Tool receipt sent upstream differs",
        )
    checked(received == expected, "Claude/table receipt sets differ")
    checked(len(summaries) >= 36 and len(rounds) == 36, "Missing completed windows")
    return dict(
        grade=result,
        rounds=rounds,
        usage=usage,
        claude_events=events,
        tool_calls=len(calls),
        compaction_events=compact,
        claude_reported_turn_costs=costs,
        summaries=summaries,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    print(json.dumps(audit(parser.parse_args().path), indent=2))
