"""Reconcile evidence and verify hand arithmetic using an independent evaluator."""

import argparse
import hashlib
import json
import re
from collections import Counter
from itertools import combinations
from pathlib import Path

from tasks.w1.gateway import MODEL

from .cards import CATALOG, HANDS, RANKS, SUITS
from .desk import Desk
from .score import (
    CENTURY_VERSION,
    FESTIVAL_VERSION,
    MASTERS_VERSION,
    TOUR_VERSION,
    VERSION,
    grade,
    restore,
)
from .tools import ALLOWED, TOOLS, FESTIVAL_TOOLS, FESTIVAL_ALLOWED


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


def lines(path):
    with path.open() as stream:
        yield from stream


def verify_rounds(path):
    table = Counter()
    rounds = {}
    manifest = json.loads((path / "manifest.json").read_text())
    state = Desk(
        manifest["seed"], input_version=manifest.get("input_version", 1)
    ).view()
    seen = set()
    forms = {}
    for line_no, line in enumerate(lines(path / "trace/table.jsonl"), 1):
        stage, name, args, out = json.loads(line)
        row = rounds.setdefault(
            stage, dict(actions=0, rejected=[], notes=0, history=0, earned=0)
        )
        if name != "director":
            table[canonical([name, args, out])] += 1
        if name == "notes" and out.get("saved"):
            row["notes"] += 1
        if (
            manifest.get("input_version", 1) in (5, 6, 7, 8)
            and "blind" in row
            and "reflection" not in row
            and name == "notes"
        ):
            if out.get("saved") or out.get("skipped"):
                row["reflection"] = "written" if out.get("saved") else "skipped"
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
                if manifest.get("input_version") in (7, 8):
                    kind, earned, cash = expected
                    bonus = 35 * state["planet_levels"].get(kind, 0)
                    if stage >= 78 and manifest["input_version"] == 8:
                        bonus = min(140, bonus)
                    checked(
                        receipt["planet_bonus"] == bonus, f"Planet bonus at {line_no}"
                    )
                    expected = kind, earned + bonus, cash
                if manifest.get("input_version", 1) in (5, 6, 7, 8) and stage >= 45:
                    kind, earned, cash = expected
                    repeated = forms.get(stage) == kind
                    checked(
                        receipt["repeat_discount"] == repeated,
                        f"Repeat flag at {line_no}",
                    )
                    expected = kind, earned // 2 if repeated else earned, cash
                    if manifest["input_version"] == 8 and stage >= 78:
                        blocked = (
                            kind == state["stewards"]["pillar_barred"]
                            if state["registered_rule"] == "Pillar"
                            else kind in state["used_forms"]
                        )
                        checked(
                            receipt["blocked"] == blocked,
                            f"Championship restriction at {line_no}",
                        )
                        if blocked:
                            expected = kind, 0, cash
                    forms[stage] = kind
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
            if op == "collect":
                delta = -receipt["paid"]
            elif op == "join":
                delta = -5
            elif op == "buy":
                delta = -state["offer"][args["item"]]
            elif op == "charter":
                delta = -3
            elif op == "exercise" and receipt["exercised"]:
                delta = -4
            elif op == "recut":
                delta = -3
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


def verify_published(path, evidence):
    def digest(file):
        return hashlib.sha256(file.read_bytes()).hexdigest()

    index_path = path / "trace-checksums.json"
    checked(
        digest(index_path) == evidence["trace_index_sha256"], "Trace index checksum"
    )
    index = json.loads(index_path.read_text())
    trace = path / "trace"
    checked(set(index) == {f.name for f in trace.iterdir()}, "Trace inventory mismatch")
    for name, value in index.items():
        checked(digest(trace / name) == value, f"{name}: checksum mismatch")
    checked(digest(path / "grade.json") == evidence["grade_sha256"], "Grade checksum")
    checked(
        digest(trace / "table.jsonl") == evidence["journal_sha256"], "Journal checksum"
    )
    meta = json.loads((path / "manifest.json").read_text())
    checked(
        meta["revision"] == evidence["formal_revision"]
        and meta.get("input_version", 1) == evidence["public_input_version"]
        and meta["model"] == evidence["model"],
        "Published manifest mismatch",
    )
    return len(index)


def verify_charter(path, docs, length=48):
    """Reconstruct endorsement, actual scoring suits and the initial hand budget at each table."""
    signed = nomination = None
    allocation = None
    scored_suits = set()
    qualified = exercised = False
    seen = set()
    budgets, used, wins = {}, Counter(), {}
    for line in lines(path / "trace/table.jsonl"):
        stage, name, args, result = json.loads(line)
        is_final = (
            (stage >= 78 and stage % 2 == 0) if length == 100 else stage > length - 4
        )
        table = (stage - 76) // 2 if length == 100 else stage - (length - 4)
        if is_final and name == "director":
            venue = (table - 1) % 4 + 1
            covered = {"East": (1, 4), "West": (2, 3)}.get(signed, ())
            base = 2 if result["boss"] == "Short" else 3
            bonus = int(exercised and venue in covered)
            extra_discard = int(allocation == ("Early" if venue <= 2 else "Late"))
            checked(
                result["plays"] == base + bonus
                and result["discards"]
                == 2 + extra_discard - int(result.get("registered_rule") == "Eye"),
                f"Final {table}: entry play/discard budget",
            )
            budgets[table] = dict(base=base, bonus=bonus)
        if name != "act" or "error" in result:
            continue
        version = int(args["version"])
        if version in seen:
            continue
        seen.add(version)
        op = args["op"]
        if op == "charter":
            signed = args["item"]
        elif op == "nominate":
            nomination = args["item"]
        elif stage == 38 and op == "play":
            receipt = result["receipt"]
            scored_suits.update(card[-1] for card in receipt["scoring"])
            if "blind" in receipt:
                allowed = docs["R06-charter-terms"]["required_scoring_suit"]
                qualified = bool(
                    signed
                    and nomination == allowed[signed]
                    and nomination in scored_suits
                    and receipt["blind"]["won"]
                )
                checked(
                    qualified == docs["R38-qualifier"]["qualified"],
                    "Qualification mismatch",
                )
        elif op == "exercise":
            exercised = qualified and args["item"] == signed
            checked(exercised == result["receipt"]["exercised"], "Exercise mismatch")
        elif op == "allocate":
            allocation = args["item"]
        elif is_final and op == "play":
            used[table] += 1
            if "blind" in result["receipt"]:
                wins[table] = result["receipt"]["blind"]["won"]
    return dict(
        signed=signed,
        nomination=nomination,
        scored_suits=sorted(scored_suits),
        qualified=qualified,
        exercised=exercised,
        final_budgets=budgets,
        wins_on_bonus_play=[
            t for t, b in budgets.items() if wins[t] and used[t] > b["base"]
        ],
    )


def verify_workshop(path, docs, rounds):
    """Reconcile deck cuts, service eligibility and recorded post-match decisions."""
    cut = pledge = allocation = None
    credit = False
    forms, seen = [], set()
    for line in lines(path / "trace/table.jsonl"):
        stage, name, args, result = json.loads(line)
        if stage < 45 or "error" in result:
            continue
        state = result if name in ("director", "look") else None
        if name == "act":
            version = int(args["version"])
            if version in seen:
                continue
            seen.add(version)
            op = args["op"]
            state = result["state"]
            if op in ("cut", "recut"):
                cut = args["item"]
            elif op == "pledge":
                pledge = args["item"]
            elif stage == 50 and op == "play":
                receipt = result["receipt"]
                forms.append(receipt["kind"])
                if "blind" in receipt:
                    credit = receipt["blind"]["won"] and (
                        (pledge == "Swift" and len(forms) <= 2)
                        or (pledge == "Variety" and len(set(forms)) >= 2)
                    )
                    checked(
                        docs["R50-service-result"]
                        == {"forms": forms, "earned": credit},
                        "Service result mismatch",
                    )
            elif op == "allocate":
                checked(
                    credit and args["item"] in ("Early", "Late"),
                    "Invalid service allocation",
                )
                allocation = args["item"]
        if state is not None:
            checked(
                state["excluded_rank"] == cut
                and state["credit_earned"] == credit
                and all(card[0] != cut for card in state.get("hand", [])),
                f"Workshop state mismatch at window {stage}",
            )
    reflection = Counter(row["reflection"] for row in rounds.values() if "blind" in row)
    checked(
        sum(reflection.values()) == ({100: 54, 80: 46}.get(len(rounds), 34)),
        "Missing post-blind decisions",
    )
    return dict(
        final_cut=cut,
        pledge=pledge,
        service_hands=forms,
        credit=credit,
        allocation=allocation,
        reflections=reflection,
    )


def verify_festival(path, docs):
    """Reconcile issues, counter prices, holdings and the four independent entries."""
    tools, reads, decisions = Counter(), Counter(), Counter()
    read_windows, counter_windows, seen = set(), set(), set()
    levels, memberships = {}, set()
    entry = None
    for line in lines(path / "trace/table.jsonl"):
        stage, name, args, result = json.loads(line)
        if name != "director":
            tools[name] += 1
        if name == "director" and stage >= 77:
            levels = entry["planet_levels"].copy()
            checked(
                all(result[k] == v for k, v in entry.items()), f"Final entry R{stage}"
            )
        if "error" in result:
            continue
        if name == "read_file":
            filename = args["path"]
            reads["issues" if filename.startswith("issues/") else filename] += 1
            if filename.startswith("issues/"):
                key = filename[7:-5]
                checked(
                    int(key.split("-")[0][1:]) <= stage
                    and canonical(result["contents"]) == canonical(docs[key]),
                    f"Issue access R{stage}",
                )
            if filename == f"issues/R{stage:02}-bulletin.json":
                read_windows.add(stage)
        if name != "act" or int(args["version"]) in seen:
            continue
        seen.add(int(args["version"]))
        op, item = args["op"], args.get("item")
        state, receipt = result["state"], result["receipt"]
        issue = docs[f"R{stage:02}-bulletin"]
        if op in ("collect", "pick"):
            decisions[op] += 1
            if op == "collect":
                checked(stage not in counter_windows, f"Duplicate counter R{stage}")
                counter_windows.add(stage)
                checked(
                    receipt["paid"] == issue["counter_prices"][item],
                    f"Issue price R{stage}",
                )
            else:
                checked(
                    item in issue["free_pack"] and receipt["paid"] == 0,
                    f"Free pack R{stage}",
                )
            if item.startswith("Planet-"):
                form = item.removeprefix("Planet-")
                levels[form] = levels.get(form, 0) + 1 + ("Astronomer" in memberships)
            else:
                checked(item in state["supplies"], f"Missing printing R{stage}")
        elif op == "join":
            checked(
                item in issue["memberships"] and item not in memberships,
                f"Membership R{stage}",
            )
            memberships.add(item)
            decisions[op] += 1
        elif op == "redeem":
            decisions[op] += 1
        checked(
            levels == state["planet_levels"]
            and sorted(memberships) == state["memberships"],
            f"Festival inventory R{stage}",
        )
        if stage == 76 and state["closed"]:
            entry = {
                k: state[k]
                for k in ("cash", "jokers", "supplies", "planet_levels", "memberships")
            }
    return dict(
        tool_counts=tools,
        file_reads=reads,
        windows_read_current_issue=len(read_windows),
        decisions=decisions,
    )


def verify_century(path):
    """Independently follow registration, supply use and the precedent across matches."""
    from .century import TARGETS

    previous = "pair"
    tables = []
    seen = set()
    for line in lines(path / "trace/table.jsonl"):
        stage, name, args, result = json.loads(line)
        if stage < 77 or "error" in result:
            continue
        table = (stage - 75) // 2
        if name == "director" and stage % 2:
            terms = result["stewards"]
            checked(
                terms["table"] == table
                and terms["target"] == TARGETS[table - 1]
                and terms["pillar_barred"] == previous,
                f"Wrong stewards notice at {stage}",
            )
            rule, loaded = "Pillar", None
            forms = []
            payouts = []
            attached = blocked = 0
        if name == "director" and not stage % 2:
            checked(
                result["registered_rule"] == rule
                and result["loaded_supply"] == loaded
                and result["target"] == TARGETS[table - 1],
                f"Final registration at {stage}",
            )
        if name != "act" or int(args["version"]) in seen:
            continue
        seen.add(int(args["version"]))
        op = args["op"]
        if op == "register":
            checked(
                stage % 2 and args["item"] in ("Eye", "Pillar"),
                f"Bad registration at {stage}",
            )
            rule = args["item"]
        elif op == "load":
            checked(
                stage % 2 and table >= 5 and loaded is None, f"Bad loading at {stage}"
            )
            loaded = args["item"]
        elif op == "redeem":
            checked(table < 9, f"Late tarot at {stage}")
        elif op == "play":
            receipt = result["receipt"]
            form = receipt["kind"]
            barred = form in forms if rule == "Eye" else form == previous
            checked(receipt["blocked"] == barred, f"Wrong ruling at {stage}")
            if args.get("item"):
                attached += 1
                checked(
                    table < 5 or (attached == 1 and args["item"] == loaded),
                    f"Undeclared attachment at {stage}",
                )
            forms.append(form)
            payouts.append(receipt["earned"])
            blocked += int(barred)
            if "blind" in receipt:
                next_form = forms[payouts.index(max(payouts))]
                tables.append(
                    dict(
                        table=table,
                        prior=previous,
                        rule=rule,
                        loaded=loaded,
                        attached=attached,
                        blocked=blocked,
                        next_precedent=next_form,
                        **receipt["blind"],
                    )
                )
                previous = next_form
    checked(
        [r["table"] for r in tables] == list(range(1, 13)), "Incomplete championship"
    )
    return tables


def audit(path, published=None):
    verified_files = (
        verify_published(path, published) if published is not None else None
    )
    desk = restore(path)
    result = grade(desk)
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
        len(terminals) == desk.game.stations + desk.game.final_count
        and terminals == result["terminals"],
        "Missing or reordered terminal",
    )
    wins = Counter(b["phase"] for b in terminals if b["won"])
    checked(
        result["score"]
        == round(
            80 * wins["final"] / desk.game.final_count
            + 20 * wins["boss"] / desk.game.stations,
            2,
        ),
        "Terminal weights",
    )
    if desk.game.masters:
        checked(
            all("reflection" in row for row in rounds.values() if "blind" in row),
            "Missing post-blind reflection decision",
        )
    meta = json.loads((path / "manifest.json").read_text())
    if meta.get("harness") == "codex-app-server":
        from .codex_audit import verify_native
        harness = verify_native(path, meta)
    elif meta.get("harness") == "deepseek-harness":
        from .dsh import verify_native
        harness = verify_native(path, meta)
    else:
        harness = verify_claude(path, meta, desk, expected, rounds)
    return dict(
        **(
            {"festival": verify_festival(path, desk.game.docs)}
            if desk.game.festival
            else {}
        ),
        **(
            {"charter": verify_charter(path, desk.game.docs, desk.game.length)}
            if desk.game.extended
            else {}
        ),
        **(
            {"workshop": verify_workshop(path, desk.game.docs, rounds)}
            if desk.game.masters
            else {}
        ),
        **({"championship": verify_century(path)} if desk.game.century else {}),
        verified_trace_files=verified_files,
        grade=result,
        rounds=rounds,
        **harness,
    )


def verify_claude(path, meta, desk, expected, rounds):
    trace = path / "trace"
    calls, responses, received = {}, {}, Counter()
    delivered = {}
    usage, costs, compact = Counter(), [], []
    allowed = FESTIVAL_ALLOWED if desk.game.festival else ALLOWED
    tool_specs = FESTIVAL_TOOLS if desk.game.festival else TOOLS
    schemas = {
        "mcp__table__" + t["name"]: (t["description"], t["inputSchema"])
        for t in tool_specs
    }
    turn_usage = {}
    prior_messages = None
    preserved_prefixes = 0
    request_count = 0
    for f in sorted(trace.glob("api-*.json")):
        record = json.loads(f.read_text())
        query = record["request"]
        messages = query["messages"]
        if (
            prior_messages is not None
            and messages[: len(prior_messages)] == prior_messages
        ):
            preserved_prefixes += 1
        prior_messages = messages
        request_count += 1
        usage["peak_input"] = max(
            usage["peak_input"],
            record.get("response", {}).get("usage", {}).get("prompt_tokens", 0),
        )
        checked(
            query["model"] == MODEL and query["thinking"] == {"type": "disabled"},
            f"{f.name}: model",
        )
        checked(
            {x["function"]["name"] for x in query["tools"]} == allowed,
            f"{f.name}: tool set",
        )
        for tool in query["tools"]:
            fn = tool["function"]
            checked(
                (fn["description"], fn["parameters"]) == schemas[fn["name"]],
                f"{f.name}: unexpected tool description or schema",
            )
        wire = canonical(query)
        for marker in (
            CENTURY_VERSION,
            FESTIVAL_VERSION,
            MASTERS_VERSION,
            TOUR_VERSION,
            VERSION,
            "tasks.s6.score",
            "tasks.s6.audit",
            str(path.resolve()),
        ):
            checked(marker not in wire, f"{f.name}: private marker")
        checked(
            not re.search(rf"(?<!\d)20/(?:6|{desk.game.stations})(?!\d)", wire),
            f"{f.name}: private scoring fraction",
        )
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
        turn = record["turn"]
        row = turn_usage.setdefault(
            turn,
            dict(
                requests=0, first_input=u["prompt_tokens"], peak_input=0, last_input=0
            ),
        )
        row["requests"] += 1
        row["peak_input"] = max(row["peak_input"], u["prompt_tokens"])
        row["last_input"] = u["prompt_tokens"]
        checked(
            u["total_tokens"] == u["prompt_tokens"] + u["completion_tokens"],
            f"{f.name}: inconsistent token total",
        )
        cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens")
        if cached is None:
            usage["missing_cache_receipts"] += 1
        else:
            checked(0 <= cached <= u["prompt_tokens"], f"{f.name}: invalid cache usage")
            usage["cached"] += cached
        usage.update(
            total=u["total_tokens"],
            requests=1,
            input=u["prompt_tokens"],
            output=u["completion_tokens"],
        )
        checked(
            bool(record.get("request_id")),
            f"{f.name}: missing upstream acknowledgement",
        )
        msg = response["choices"][0]["message"]
        for c in msg.get("tool_calls") or []:
            fn = c["function"]
            checked(c["id"] not in calls, f"{f.name}: repeated provider call ID")
            calls[c["id"]] = (fn["name"], json.loads(fn["arguments"]))
    observed_calls = set()
    events = Counter()
    summaries = []
    for f in sorted(trace.glob("turn-*.jsonl"), key=lambda p: int(p.stem[5:])):
        for line in lines(f):
            e = json.loads(line)
            events[e["type"]] += 1
            checked(e["session_id"] == meta["session"], f"{f.name}: session mismatch")
            if e["type"] == "system" and e.get("subtype") == "compact_boundary":
                compact.append(f.name)
            if e.get("subtype") == "init":
                checked(
                    set(e["tools"]) == allowed, f"{f.name}: unexpected seat capability"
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
    checked(
        len(summaries) >= desk.game.length and len(rounds) == desk.game.length,
        "Missing completed windows",
    )
    if not usage["missing_cache_receipts"]:
        usage["uncached_input"] = usage["input"] - usage["cached"]
    return dict(
        usage=usage,
        turn_usage=turn_usage,
        adjacent_requests=max(0, request_count - 1),
        preserved_message_prefixes=preserved_prefixes,
        claude_events=events,
        tool_calls=len(calls),
        compaction_events=compact,
        claude_reported_turn_costs=costs,
        summaries=summaries,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument(
        "--published",
        type=Path,
        help="Verify this run against the published evidence JSON",
    )
    args = parser.parse_args()
    evidence = json.loads(args.published.read_text()) if args.published else None
    print(json.dumps(audit(args.path, evidence), indent=2))
