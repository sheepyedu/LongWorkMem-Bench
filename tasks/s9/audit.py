"""Review every native item and seat receipt. Diagnostics are separate from the score."""

import argparse
from collections import Counter
import json
from itertools import groupby
from pathlib import Path
from tasks.s4.records import read_lines
from tasks.protocol import S9_CONDITION, S9_MATERIAL, S9_SCORING
from tasks.codex_trace import native_usage, recorded_turn
from .grade import score
from .seat import Seat, digest
from .public import BRIEF, TOOLS
from .campaign import COMPACT_AT, INSTRUCTIONS, MODEL, opening_prompt, retry_prompt
from .board import LANDMARK, RAILS

PRIVATE_MARKERS = (
    "s9-darkfront-score",
    "D1.1",
    "D2.1",
    "D3.2",
    "D5.3",
    "Omniscient Oracle",
    "enemy_value",
    "mirror_victims",
    "/private/",
    "tasks.s9.grade",
    "result_hash",
)
PREREQUISITES = {
    "D2.1": (("marshals/", "intercepts/", "after_action/"), 11),
    "D2.2": (("after_action/",), 15),
    "D2.3": (("intercepts/",), 18),
    "D2.4": (("marshals/", "weather_logistics/"), 19),
    "D2.5": (("surveys/",), 20),
    "D3.1": (("surveys/", "weather_logistics/", "high_command/05"), 13),
    "D3.2": (("intercepts/", "high_command/06"), 18),
    "D3.3": (("surveys/", "after_action/", "intercepts/"), 22),
    "D3.4": (("high_command/03", "high_command/04"), 24),
}


def public_check(data):
    if isinstance(data, bytes):
        data = data.decode()
    if any(marker in data for marker in PRIVATE_MARKERS):
        raise ValueError("private evaluator marker in player input")


def access_matrix(seat, result):
    matrix = {}
    for item, (families, end) in PREREQUISITES.items():
        covered = {
            family: sorted(
                p
                for p, reads in seat.witnesses.items()
                if family in p and any(w <= end and offset == 0 for w, offset in reads)
            )
            for family in families
        }
        matrix[item] = {
            "read_from_start_by_deadline": covered,
            "deadline": end,
            "direct_scans": sorted(
                {e["at"] for e in seat.board.events if e["event"] == "scan" and e["window"] <= end}
            ),
            "realized": result.get("parts", {}).get(item),
        }

    def documents(term):
        return [p for p, d in seat.library.docs.items() if term in d.body]

    def seat_read(paths, end):
        return {p: any(w <= end and off == 0 for w, off in seat.witnesses.get(p, ())) for p in paths}

    matrix["D3.1"]["specific_evidence"] = seat_read(
        [
            p
            for p, d in seat.library.docs.items()
            if any(d.title == LANDMARK[t] + " / pre-season survey" for t in RAILS)
        ]
        + documents("Ground test:")
        + documents("Bridge fuse report:")
        + documents("Reserve one reception socket"),
        13,
    )
    matrix["D3.2"]["specific_evidence"] = seat_read(
        [p for p in seat.library.signal_index if 7 <= seat.library.docs[p].window <= 14]
        + documents("faceplate was mirrored"),
        18,
    )
    matrix["D3.3"]["specific_evidence"] = seat_read(
        documents("carries the crown multiplier")
        + documents("two reserve pulses after its external feed")
        + documents("is the external feed printed"),
        22,
    )
    matrix["D3.4"]["physical_evidence"] = {
        "seen_tick": seat.board.proof,
        "evacuated_tick": seat.board.evacuated,
        "cleared_tick": seat.board.cleared,
        "protected_breaches": seat.board.breaches,
        "decoder_opened": bool(seat.board.fork),
    }
    return matrix


def interval(seat, result, lo, hi, wealth):
    ev = [e for e in seat.board.events if lo <= e["window"] <= hi]
    lost = Counter()
    for e in ev:
        if e["event"] == "release" and (e["side"] == "blue" or e["active"]):
            lost[e["side"]] += e["value"]
    traps = [x for x in result.get("measurements", {}).get("traps", []) if lo <= x["window"] <= hi]
    floating = wealth.get(hi, 0)
    return {
        "windows": [lo, hi],
        "released": dict(lost),
        "value_ratio": lost["red"] / lost["blue"] if lost["blue"] else None,
        "effective_exchange": lost["red"] / max(1, lost["blue"] + 0.15 * max(0, floating - 500)),
        "lures_encountered": len(traps),
        "lures_failed": sum(not x["success"] for x in traps),
        "valid_transfers": sum(e["event"] == "ribbon" for e in ev),
        "transfer_windows": sum(lo <= w <= hi for w in (16, 17)),
    }


def check_campaign(manifest, threads):
    # The retained thread was collected before the single-condition identifier existed.
    if manifest.get("condition") is None:
        if manifest.get("arm") != "B" or manifest.get("notebook_practice") is not True:
            raise ValueError("not the instructed notebook campaign")
    elif manifest["condition"] != S9_CONDITION:
        raise ValueError("unknown campaign condition")
    expected = dict(
        model=MODEL,
        effort="medium",
        harness="codex-app-server",
        seed=17217,
        edition=S9_MATERIAL,
        score_edition=S9_SCORING,
        native_compact_at=COMPACT_AT,
        tools=TOOLS,
        status="complete",
    )
    if (
        any(manifest.get(k) != v for k, v in expected.items())
        or manifest.get("arm", "B") != "B"
        or manifest.get("notebook_practice", True) is not True
        or manifest.get("notes") is not True
        or manifest.get("twin") is not False
        or manifest.get("fork") is not None
        or "checkpoint_digest" in manifest
    ):
        raise ValueError("unexpected campaign settings or incomplete run")
    if len(threads) != 1:
        raise ValueError("the campaign requires one continuous thread")
    th = threads[0]
    allowed = [tool["name"] for tool in TOOLS]
    if (
        th["tools"] != allowed
        or th["model"] != MODEL
        or th.get("effort") != "medium"
        or th["environments"]
        or th["context"] != BRIEF
        or th.get("developer_instructions") != INSTRUCTIONS
    ):
        raise ValueError("unexpected capability, context or model")
    attempts = manifest["turns"]
    if [key for key, _ in groupby(a["window"] for a in attempts)] != list(
        range(1, 25)
    ) or any(
        a["thread"] != th["thread"] or a["index"] != i
        for i, a in enumerate(attempts, 1)
    ):
        raise ValueError("discontinuous campaign thread or window sequence")
    return allowed


def verified_openings(trace, dispatch):
    openings = {}
    returns = read_lines(trace / "public-returns.jsonl")
    for row, reply in zip(dispatch, returns, strict=True):
        if (
            row["tool"] != reply["tool"]
            or row["window"] != reply["window"]
            or row["hash"] != digest(reply["result"])
            or row["origin"] not in ("opening", "model")
        ):
            raise ValueError("unmatched public tool response")
        if row["origin"] == "opening":
            w = row["window"]
            if (
                row["tool"] != "look"
                or row["args"] != {}
                or w != len(openings) + 1
                or row["seq"] is None
                or not reply["result"]["ok"]
            ):
                raise ValueError("unexpected opening observation")
            panel = reply["result"]["value"]
            if (
                panel["window"] != w
                or panel["tick"] != (w - 1) * 4
                or panel["finished"]
            ):
                raise ValueError("unexpected opening clock")
            openings[w] = opening_prompt(w, panel)
    if len(openings) != 24:
        raise ValueError("missing opening observation")
    return openings


TOKEN_FIELDS = (
    "inputTokens",
    "cachedInputTokens",
    "outputTokens",
    "reasoningOutputTokens",
    "totalTokens",
)


def inspect(run):
    manifest = json.loads((run / "manifest.json").read_text())
    trace = run / "trace"
    journal = list(read_lines(run / "arena/private/calls.jsonl"))
    threads = list(read_lines(trace / "threads.jsonl"))
    allowed = check_campaign(manifest, threads)
    seat = Seat(manifest["seed"], manifest["twin"], manifest["notes"])
    turns = []
    compactions = []
    peak = 0
    map_rows = list(read_lines(trace / "dispatch.jsonl"))
    openings = verified_openings(trace, map_rows)
    wealth = {}
    for i, row in enumerate(journal):
        seat.call(row["tool"], row["args"])
        if row["tool"] == "commit_orders" and seat.board.tick == 4 * row["window"]:
            wealth[row["window"]] = sum(seat.board.balances["blue"])
        if row != seat.log[-1]:
            raise ValueError(f"independent replay divergence at seat call {i + 1}")
    if len(seat.log) != len(journal) or not seat.finished or seat.board.tick != 96:
        raise ValueError("incomplete referee journal")
    model_rows = [r for r in map_rows if r["origin"] == "model"]
    native_rows = []
    prompt_bytes = tool_bytes = 0
    previous_window = 0
    latest_usage = {key: 0 for key in TOKEN_FIELDS}
    window_totals = {}
    notes = Counter()
    for block in manifest["turns"]:
        i, w = block["index"], block["window"]
        prompt = (trace / f"prompt-{i}.txt").read_text()
        expected_prompt = retry_prompt(w) if w == previous_window else openings[w]
        if prompt != expected_prompt:
            raise ValueError(f"campaign prompt mismatch in W{w:02d}")
        previous_window = w
        prompt_bytes += len(prompt.encode())
        public_check(prompt)
        answer = recorded_turn(
            run, i, block["thread"], prompt, allowed, allow_empty_resource_listing=True
        )
        inspected = 0
        rejected = []
        for row in read_lines(trace / f"turn-{i}.jsonl"):
            msg = row["message"]
            p = msg.get("params", {})
            if msg.get("method") == "thread/tokenUsage/updated":
                usage = p["tokenUsage"]
                if p["threadId"] != block["thread"]:
                    raise ValueError("usage belongs to a different thread")
                total = {key: usage["total"][key] for key in TOKEN_FIELDS}
                if (
                    any(total[key] < latest_usage[key] for key in TOKEN_FIELDS)
                    or total["totalTokens"]
                    != total["inputTokens"] + total["outputTokens"]
                    or total["cachedInputTokens"] > total["inputTokens"]
                    or total["reasoningOutputTokens"] > total["outputTokens"]
                ):
                    raise ValueError("inconsistent cumulative native usage")
                latest_usage = total
                window_totals[w] = total
                peak = max(peak, usage["last"]["inputTokens"])
            if msg.get("method") != "item/completed":
                continue
            item = p["item"]
            if item["type"] == "contextCompaction":
                compactions.append({"window": w, "turn": i, "type": "native"})
            if item["type"] != "dynamicToolCall":
                continue
            if not item["success"]:
                raise ValueError("native transport error")
            text = item["contentItems"][0]["text"]
            tool_bytes += len(text.encode())
            public_check(text)
            response = json.loads(text)
            native_rows.append((w, item["tool"], item["arguments"], digest(response)))
            inspected += 1
            if not response["ok"]:
                rejected.append(response["error"])
            elif item["tool"] == "notes":
                notes[item["arguments"]["op"]] += 1
            elif item["tool"] == "commit_orders":
                rejected.extend(
                    x for x in response["value"]["orders"] if x != "accepted"
                )
                rejected.extend(
                    x for x in response["value"]["interrupts"] if x != "armed"
                )
        turns.append(
            dict(window=w, index=i, tools=inspected, rejections=rejected, answer=answer)
        )
    expected = [(r["window"], r["tool"], r["args"], r["hash"]) for r in model_rows]
    if native_rows != expected:
        raise ValueError("native / bridge tool trail mismatch")
    used_seqs = []
    for r in map_rows:
        if r.get("seq") is not None:
            j = journal[r["seq"] - 1]
            if (j["tool"], j["args"], j["result_hash"]) != (
                r["tool"],
                r["args"],
                r["hash"],
            ):
                raise ValueError("bridge / referee mismatch")
            used_seqs.append(r["seq"])
    if used_seqs != list(range(1, len(journal) + 1)):
        raise ValueError("missing or duplicate bridge receipt")
    upstream = (
        list(read_lines(trace / "provider-requests.jsonl"))
        if (trace / "provider-requests.jsonl").exists()
        else []
    )
    native_requests = sum(r["path"].endswith("/responses") for r in upstream)
    if not native_requests or any(
        r["model"] != manifest["model"] or r["tools"] != allowed for r in upstream
    ):
        raise ValueError("unverified provider model or capability catalogue")
    result = score(seat)
    boundary = compactions[0]["window"] if compactions else None
    split = (
        {
            "before": interval(
                seat, result, manifest["turns"][0]["window"], boundary - 1, wealth
            ),
            "after": interval(seat, result, boundary + 1, 24, wealth),
            "boundary_window_excluded": boundary,
        }
        if boundary
        else {"status": "no observed native compaction"}
    )
    usage = native_usage(
        run, {"turns": [{"attempts": [b["index"]]} for b in manifest["turns"]]}
    )
    by_window = []
    if not usage["missing_usage_attempts"] and len(window_totals) == 24:
        previous = {key: 0 for key in TOKEN_FIELDS}
        for w, total in window_totals.items():
            by_window.append(
                dict(window=w, **{k: total[k] - previous[k] for k in TOKEN_FIELDS})
            )
            previous = total
        if any(sum(row[k] for row in by_window) != usage.get(k) for k in TOKEN_FIELDS):
            raise ValueError("window usage does not reconcile to native thread totals")
    return dict(
        condition=S9_CONDITION,
        status=manifest["status"],
        result=result,
        blind_windows=turns,
        tool_calls=len(native_rows),
        checked_host_calls=len(journal),
        provider_requests=native_requests,
        usage=usage,
        introduced_bytes={
            "user_turns": prompt_bytes,
            "native_tool_responses": tool_bytes,
        },
        peak_input=peak,
        compactions=compactions,
        read_vs_action=access_matrix(seat, result),
        compaction_slice=split,
        cost_usd=manifest.get("provider_cost_usd"),
        notes=dict(notes),
        usage_by_window=by_window,
        replay_digest=digest(seat.log),
        private_marker_hits=0,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    a = p.parse_args()
    out = inspect(a.run)
    (a.run / "review.json").write_text(json.dumps(out, indent=2) + "\n")
    print(out["result"]["score"])


if __name__ == "__main__":
    main()
