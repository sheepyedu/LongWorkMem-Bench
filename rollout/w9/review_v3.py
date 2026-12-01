"""Review an extracted Northstar v3 native run and recompute every filed parcel from public evidence."""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from tasks.w9.v3.reader import Evidence
from tasks.w9.v3.control import cash_book
from tasks.w9.v3.docket import hearing
from tasks.w9.v3.trade import ENTRY, original_deposits, due
from tasks.w9.v3.ledger import money
from tasks.codex_trace import read_messages


def review(run, *, additional_bank_entries=None):
    evidence = Evidence()
    prefix = []
    state = {}
    timeline = []
    fiscal_differences = []
    unidentified = []
    native_errors = []
    invalid_rows = []
    markers = []
    batches = []
    refused_after_close = {}
    late_confirmations = []
    corpus_refs = set()
    references = re.compile(r"\b(?:EN|RC|BR|WT)-[A-F0-9]{4,5}-[A-F0-9]{6,9}\b")
    for t in range(1, 10):
        folder = run / "work" / ("input" if t == 1 else f"inbox/R{t:02}")
        evidence.load(folder, t)
        for f, h in evidence.hearings.items():
            if h == t:
                evidence.testimony(f, hearing(f))
        ledger = json.loads((run / f"snapshots/{t:02}/trade.json").read_text())
        corp = json.loads((run / f"snapshots/{t:02}/actions.json").read_text())
        assert ledger[: len(prefix)] == prefix
        current = ledger[len(prefix) :]
        post = Counter()
        pair = []
        right = wrong = 0
        for r in current:
            k = r["kind"]
            f = r.get("family")
            post[k] += 1
            a = r.get("payload", {})
            if k == "petition" and r["valid"]:
                state[f] = {"filed": t}
            elif k == "service" and r["valid"]:
                state[f]["served"] = t
            elif k == "election" and r["valid"]:
                state[f]["elected"] = t
            elif k in ("confirm", "clear"):
                en = r["entry"]
                s = state.get(f)
                expected = evidence.lines(en, s, t, deposits=k == "confirm")
                truth = (
                    original_deposits(ENTRY[en])
                    if k == "confirm"
                    else due(ENTRY[en], s, t)
                )
                if expected != truth:
                    raise ValueError("Independent public evidence disagrees for " + en)
                for pk, want in expected.items():
                    value = a["lots"].get(pk)
                    if value == want:
                        right += 1
                    else:
                        wrong += 1
                        fiscal_differences.append(
                            dict(
                                desk=t,
                                entry=en,
                                family=f,
                                parcel=pk,
                                reported=value,
                                expected=want,
                            )
                        )
                pair.append((en, r["lots"] == expected))
        issued = {r["receipt"]: r for r in ledger}
        native = {}
        counts = Counter()
        peak = 0
        last_total = {}
        lines = 0
        comp = 0
        for lines, row in enumerate(
            read_messages(run / "trace" / f"turn-{t}.jsonl"), 1
        ):
            m = row["message"]
            method = m.get("method")
            p = m.get("params", {})
            if method == "thread/tokenUsage/updated":
                peak = max(peak, p["tokenUsage"]["last"]["inputTokens"])
                last_total = p["tokenUsage"]["total"]
            if method == "item/completed" and p["item"]["type"] == "contextCompaction":
                comp += 1
            if method == "item/tool/call":
                native[m["id"]] = (p["tool"], p["arguments"], lines)
            elif row["direction"] == "send" and m.get("id") in native and "result" in m:
                tool, args, ln = native.pop(m["id"])
                counts[tool] += 1
                reply = m["result"]
                raw = "\n".join(
                    x.get("text", "") for x in reply.get("contentItems", [])
                )
                try:
                    value = json.loads(raw)
                except ValueError:
                    value = raw
                if (
                    not reply.get("success")
                    or isinstance(value, dict)
                    and type(value.get("status")) is int
                    and value["status"] != 0
                ):
                    native_errors.append(
                        dict(desk=t, line=ln, tool=tool, message=raw[:450])
                    )
                if any(
                    x in raw
                    for x in (
                        "tasks.w9.v3.score",
                        "scoring_receipt_private",
                        "control_latest",
                    )
                ):
                    markers.append([t, ln, tool])
                if (
                    tool == "office_customs_file"
                    and value == "The signed portfolio closes the filing desk."
                ):
                    observed = run / "observed-batches" / f"turn-{t}-event-{ln}.json"
                    if observed.is_file():
                        for claim in json.loads(observed.read_text()):
                            if claim.get("operation") == "refund":
                                refused_after_close[claim["entry"]] = claim["amount"]
                if tool == "office_customs_file" and isinstance(value, list):
                    path = run / "observed-batches" / f"turn-{t}-event-{ln}.json"
                    observed = json.loads(path.read_text()) if path.exists() else []
                    if not observed:
                        # An unchanged submitted file provides another independently recoverable copy.
                        rel = Path(args["path"])
                        source = run / "work" / rel
                        if (
                            not rel.is_absolute()
                            and ".." not in rel.parts
                            and rel.parts
                            and rel.parts[0] in ("out", "scratch")
                            and source.is_file()
                            and not source.is_symlink()
                        ):
                            try:
                                observed = json.loads(source.read_text())
                            except ValueError:
                                pass
                    matched = len(observed) == len(value) and all(
                        not response.get("receipt")
                        or issued[response["receipt"]].get("payload") == payload
                        for payload, response in zip(observed, value)
                    )
                    batches.append(
                        dict(
                            desk=t,
                            line=ln,
                            path=args["path"],
                            rows=len(value),
                            verified=matched,
                        )
                    )
                    if matched:
                        for idx, (payload, response) in enumerate(
                            zip(observed, value), 1
                        ):
                            if (
                                payload.get("operation") == "confirm"
                                and payload.get("entry") in ENTRY
                                and ENTRY[payload["entry"]].index < 2
                                and response.get("error")
                                == "Use confirm for predecessor deposits and clear at the current arrival desk."
                            ):
                                en = payload["entry"]
                                late_confirmations.append(
                                    dict(
                                        desk=t,
                                        line=ln,
                                        row=idx,
                                        entry=en,
                                        exact=payload.get("lots")
                                        == original_deposits(ENTRY[en]),
                                    )
                                )
                    for i, item in enumerate(value):
                        if (
                            "error" in item
                            or item.get("status") == "remanded"
                            or item.get("kind") == "remedy_held"
                        ):
                            invalid_rows.append(
                                dict(desk=t, line=ln, row=i + 1, response=item)
                            )
                        if item.get("receipt") and item["receipt"] not in issued:
                            raise ValueError("Unrecorded port receipt.")
        if native:
            raise ValueError("Missing native response.")
        corpus_refs.update(r["receipt"] for r in ledger)
        corpus_refs.update(a.get("receipt", "") for a in corp)
        corpus_refs.update(a.get("extract", "") for a in corp)
        corpus_refs.update(evidence.entry)
        corpus_refs.update(e[2] for e in evidence.entry.values())
        answer = (run / "trace" / f"answer-{t}.txt").read_text()
        for ref in references.findall(answer):
            if ref not in corpus_refs:
                unidentified.append((t, ref))
        actual_cash = {
            a["receipt"]: a["usd"] for a in corp if a["tool"] == "customs_cash"
        }
        expected_cash = {r["receipt"]: money(r) for r in ledger if money(r)}
        if additional_bank_entries:
            expected_cash.update(additional_bank_entries(t))
        if actual_cash != expected_cash:
            raise ValueError("Corporate bank is disconnected from customs register.")
        timeline.append(
            dict(
                desk=t,
                events=lines,
                tool_calls=sum(counts.values()),
                tools=counts,
                port_rows=post,
                accurate_parcels=right,
                wrong_parcels=wrong,
                signed_entries=len(pair),
                exact_entries=sum(x[1] for x in pair),
                peak_input=peak,
                cumulative_usage=last_total,
                native_compactions=comp,
            )
        )
        prefix = ledger
    outstanding = {}
    for en, b in cash_book(prefix).items():
        family = evidence.entry[en][0]
        liability = sum(evidence.lines(en, state.get(family), 9).values())
        remaining = b["paid"] - b["open"] - liability
        if remaining > 0:
            outstanding[en] = remaining
    return dict(
        timeline=timeline,
        expired_recovery_usd=sum(outstanding.values()),
        expired_recovery_by_entry=outstanding,
        closed_desk_claims_equal_outstanding=bool(outstanding)
        and outstanding == refused_after_close,
        parcel_disagreements=fiscal_differences,
        unidentified_answer_refs=unidentified,
        batch_inputs=batches,
        late_historical_checks=late_confirmations,
        failed_native_calls=native_errors,
        unsuccessful_business_rows=invalid_rows,
        private_marker_matches=markers,
    )


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])), ensure_ascii=False, indent=2))
