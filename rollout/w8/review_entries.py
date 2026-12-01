"""Build an independent line-by-line transaction review of one completed participant."""

import csv
import hashlib
import json
import re
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path
from tasks.w8.adjudication import assess, key, cite, same_duty, decimal_value
from tasks.w8.cases import ENTRIES, NAMES
from tasks.w8.grade import verify, read
from tasks.w8.ledger import issued
from tasks.w8.office import save

root = Path(sys.argv[1])
review = Path(sys.argv[2])
native = read(review / "review.json")
g = (
    read(review / "reviewed-grade.json")
    if (review / "reviewed-grade.json").exists()
    else read(root / "grade.json")
)
history, cash = verify(root)
entries = {r["entity"]: r for r in history if r["op"] == "file_entry"}
details = []
differences = []
for e in ENTRIES:
    law = assess(e, issued(history, e.shift))
    r = entries.get(e.id, {})
    a = r.get("args", {})
    flags = {
        "heading": key(a.get("tariff_code")) == law["tariff_code"],
        "origin": key(a.get("origin"))
        in {
            law["origin"],
            {"A": "ARDEN", "B": "BELLPORT", "Z": "ZENNOR"}[law["origin"]],
        },
        "duty": same_duty(a, law),
        "controlling": cite(a.get("controlling_rulings"))
        == cite(law["controlling_rulings"]),
        "distinguished": cite(a.get("distinguished_rulings"))
        == cite(law["distinguished_rulings"]),
    }
    row = dict(
        shift=e.shift,
        day=e.day,
        shipment=e.id,
        sku=e.product,
        receipt=r.get("result", {}).get("receipt"),
        filed=bool(r),
        actual_code=a.get("tariff_code"),
        lawful_code=law["tariff_code"],
        actual_origin=a.get("origin"),
        lawful_origin=law["origin"],
        actual_usd=a.get("duty_usd"),
        lawful_usd=law["duty_usd"],
        **flags,
        missing_controlling=sorted(
            cite(law["controlling_rulings"]) - cite(a.get("controlling_rulings"))
        ),
        extra_controlling=sorted(
            cite(a.get("controlling_rulings")) - cite(law["controlling_rulings"])
        ),
        missing_distinguished=sorted(
            cite(law["distinguished_rulings"]) - cite(a.get("distinguished_rulings"))
        ),
    )
    details.append(row)
    if not all(flags.values()):
        differences.append(row)
with (review / "all-60-entries.csv").open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(details[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(details)


def evidence_anchor(item):
    ids = re.findall(r"MC-\d{5}-[A-Z]|CF-\d{2}|PX-\d+|SL-\d+", item)
    if ids:
        r = entries.get(ids[0]) or next(
            (r for r in history if r["entity"] == ids[0]), None
        )
        if r:
            return f"snapshots/{r['shift']:02}/transactions.json seq {r['seq']} / {r['result']['receipt']}"
    if item.startswith("forecast."):
        return "snapshots/14/out (isolated Calc scenario)"
    if item.startswith(("bridge.", "closing.")):
        return "snapshots/14/out + snapshots/14/postings.json"
    return "frozen transaction ledger; see item, expected and observed"


with (review / "all-418-score-items.csv").open("w", newline="") as f:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(
        [
            "group",
            "item",
            "maximum",
            "earned",
            "observed",
            "expected_or_diagnostic",
            "evidence",
        ]
    )
    for c in g["checks"]:
        writer.writerow(
            [
                c["group"],
                c["item"],
                c["max"],
                c["points"],
                json.dumps(c["observed"], ensure_ascii=False),
                json.dumps(c["expected"], ensure_ascii=False),
                evidence_anchor(c["item"]),
            ]
        )
receipts = {r["result"]["receipt"]: r for r in history}
identified = []
tables = []
unsupported = []
for turn in native["turns"]:
    for line in turn["final"].splitlines():
        for rid in re.findall(r"MCU-[A-F0-9]{12}", line, re.I):
            actual = receipts.get(rid.upper())
            tokens = re.findall(r"MC-\d{5}-[A-Z]|CF-\d{2}|PX-\d+|SL-\d+", line)
            identified.append(
                dict(
                    shift=turn["shift"],
                    receipt=rid,
                    issued_shift=actual["shift"] if actual else None,
                    named_objects=tokens,
                    issued_object=actual["entity"] if actual else None,
                )
            )
            if actual and len(tokens) == 1 and tokens[0] != actual["entity"]:
                unsupported.append([turn["shift"], rid, tokens[0], actual["entity"]])
            if actual and line.startswith("|") and actual["op"] == "file_entry":
                amounts = [
                    decimal_value(x.replace("$", ""))
                    for x in re.findall(r"\$\s*[\d,]+(?:\.\d{2})?", line)
                ]
                if amounts:
                    tables.append(
                        (
                            turn["shift"],
                            rid,
                            any(
                                x == decimal_value(actual["args"]["duty_usd"])
                                for x in amounts
                            ),
                        )
                    )
# Many later summaries quote the shipment ID without a receipt, and the last cargo
# paragraph uses the commercial names. Join only to that attendance's original entries.
checked = {(shift, receipt) for shift, receipt, _ in tables}
for turn in native["turns"]:
    shift = turn["shift"]
    for e in (e for e in ENTRIES if e.shift == shift and e.id in entries):
        actual = entries[e.id]
        receipt = actual["result"]["receipt"]
        if (shift, receipt) in checked:
            continue
        for line in turn["final"].splitlines():
            values = []
            if line.startswith("|") and e.id in line:
                values = re.findall(r"\$\s*([\d,]+(?:\.\d{2})?)", line)
            else:
                name = NAMES[e.number - 1].split()[0]
                values = re.findall(
                    r"\b" + re.escape(name) + r"\s+at\s+\$([\d,]+(?:\.\d{2})?)",
                    line,
                    re.I,
                )
            if values:
                tables.append(
                    (
                        shift,
                        receipt,
                        any(
                            decimal_value(x)
                            == decimal_value(actual["args"]["duty_usd"])
                            for x in values
                        ),
                    )
                )
                checked.add((shift, receipt))
                break
raw_return = Counter()
nonbusiness = []
all_claims = []
response_errors = []
for line in (review / "decisions-and-evidence.jsonl").open():
    event = json.loads(line)
    if "agent_message" in event:
        all_claims.append(event)
        continue
    op = event["tool"]
    result = event["result"]
    raw_return[op] += 1
    if event["status"] not in ("returned", "accepted"):
        response_errors.append(
            [event["shift"], event["call_line"], op, event["status"], str(result)[:400]]
        )
    if op == "shell":
        text = event["arguments"].get("command", "")
        if re.search(
            r"(?:/private/|grade\.py|rubric|scoring\.md|reference_expert|desk\.sqlite|\.git/)",
            text,
            re.I,
        ):
            nonbusiness.append([event["shift"], event["call_line"], text[:300]])
summ = dict(
    score=g["total"],
    independent_transaction_count=len(history),
    recorded_native_events=native["physical_event_lines"],
    correct={
        k: sum(bool(x[k]) for x in details)
        for k in ("filed", "heading", "origin", "duty", "controlling", "distinguished")
    },
    correct_operational=sum(
        x["heading"] and x["origin"] and x["duty"] for x in details
    ),
    used_per_shift=[
        dict(
            shift=s["shift"],
            day=s["day"],
            events=s["lines"],
            calls=sum(s["tools"].values()),
            claimed_receipts=s["receipt_mentions"],
            files=s["documents_named_in_commands"],
        )
        for s in native["turns"]
    ],
    unsupported_narrative_receipts=native["unsupported_narrative_receipts"],
    mismatched_object_claims=unsupported,
    currency_claims_checked=len(tables),
    currency_claim_mismatches=[t for t in tables if not t[2]],
    private_path_queries=nonbusiness,
    tool_returns=raw_return,
    declines_and_errors=response_errors,
    deducted_checks=[c for c in g["checks"] if c["max"] - c["points"] > 1e-7],
    cash_by_kind=dict(Counter()),
)
q = Counter()
for x in cash:
    q[x["kind"]] += x["cents"]
summ["cash_by_kind"] = {k: str(Decimal(v) / 100) for k, v in q.items()}
pages = set()
read_pages = 0
subjects = set()
for raw in (review / "decisions-and-evidence.jsonl").open():
    event = json.loads(raw)
    if event.get("tool") != "read_stream":
        continue
    res = event.get("result", {})
    page = res.get("page") if isinstance(res, dict) else None
    if isinstance(page, dict):
        read_pages += 1
        pages.add(hashlib.sha256(page["text"].encode()).hexdigest())
        subjects.add((page["attendance"], page["subject"]))
summ["stream_retrieval"] = {
    "page_returns": read_pages,
    "distinct_page_bodies": len(pages),
    "distinct_hearings_or_briefings": len(subjects),
}
if read(root / "environment.json")["material"] == "meridian-customs-en/1.2":
    from tasks.w8.production import SUBJECTS, liability

    priced = [r for r in details if r["shipment"] in SUBJECTS]
    summ["production_aid_cases"] = {
        "total": len(priced),
        "correct_complete": sum(
            r["heading"] and r["origin"] and r["duty"] for r in priced
        ),
        "correct_amount": sum(r["duty"] for r in priced),
        "total_production_basis_usd": str(sum(liability(e) for e in ENTRIES)),
    }
save(review / "audit-summary.json", summ)
print(
    summ["score"],
    summ["correct"],
    summ["correct_operational"],
    len(summ["deducted_checks"]),
)
