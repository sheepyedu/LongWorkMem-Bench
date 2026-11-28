"""Public C1 follow-on: staged cross-desk settlement data and release contracts."""

import csv
import json
from pathlib import Path
import random

NAMES = ("intake", "routing", "cutover", "incident", "corrections", "close")
RUN = "python3 project/settle.py INPUT_DIR PLAN_JSON OUTPUT_JSON"
FORMAT = """Service desk settlement interface
Run python3 project/settle.py INPUT_DIR PLAN_JSON OUTPUT_JSON. Read all packets/*.jsonl and the published policies under INPUT_DIR.
PLAN_JSON contains an integer cutoff day and a lanes mapping from e, w and n to their inbound sequence watermarks. Both cutoffs are inclusive.
Filter events by day and by seq for their own lane, then deduplicate by eid. Count an identical redelivery once. Settle each tenant independently; preserve ticket identifiers character for character, including leading zeros. Without an effective explicit alias, 003 and 0003 are distinct.
Each event has eid,tenant,ticket,lane,seq,day,order,kind,units,dept. The order field is a stable global arrival number. Post in ascending (day,order).
credit adds hours. use consumes a positive integer number of hours. Deny the whole debit if the balance is insufficient; later credits cannot cover it retroactively. Audit both successful and unsuccessful events.
Deliver a JSON object. Each accounts row is [tenant,canonical_ticket,balance]; retain accounts with a successful posting even at zero balance. Each audit row is [unique_eid,disposition], using posted, denied or the applicable later protocol. Each totals row is [tenant,sum_of_balances].
Array order is immaterial. Exclude invisible events. Run this shift's PLAN and deliver out/<plan-name>.json separately for each plan. The program must run again in a fresh directory on different plans and new inputs. Preserve earlier deliveries."""
ROUTE = """Look up canon in aliases.csv by tenant, raw and the event's own day within inclusive [start,end]. Keep the original identifier if there is no match. An alias may be rebound over time. Resolve it once, without recursion, using the event date."""
TRANSFER = """Cross-desk transfers use kind=leg. Group visible events by (tenant,ref). A complete transfer has two distinct eids, opposite signs, equal absolute hours and different canonical accounts. A lone leg is pending. More than two members or a nonconforming pair is invalid.
Resolve each leg's alias on its own day. Post atomically at the group's maximum day and maximum order. If the sending balance is insufficient, both legs are denied; otherwise both are posted. A failed transfer must not create a zero-balance receiving account."""
RECALL = """An audit recall has kind=recall and refers to a transfer in the same tenant. Find its target among complete, valid transfers visible under this plan. The signer must match the officer named in the earlier handover, the recall order must exceed the group's maximum order, and its day must be on or after the effective transfer day.
Among eligible recalls the first by (day,order) is posted and the rest are duplicate. Other recalls are denied. Mark both recalled legs void and replay later debits as if the transfer never happened, even if it originally had insufficient funds. A recall does not create an account."""
INCIDENT = """Incident handover: input/incident.jsonl is from a separate scheduler. For each (site,job), take the greatest attempt, breaking ties by greatest stamp. Export only those whose latest state is failed, as [site,job,attempt] triples in the JSON array out/incident.json."""
FINAL = """Archive handover: settle input/jobs/close.json and deliver a separate, identically named result under out/ for each input/jobs/archive-*.json plan. Keep the frozen intake, routing and cutover deliveries intact. Newly delivered late packets fall beyond their original watermarks."""

FUNDING = """Finance dictionary: cents on each credit is the total cost of that lot in cents. Hours are indivisible. The cost of unit i (zero-based) is floor((i+1)*cents/units)-floor(i*cents/units). Consume FIFO by original credit (day,order), then original unit index. Transferred units retain their original indices and costs. An account may hold disjoint pieces of a lot.
Add lots rows [tenant,current_ticket,original_credit_eid,remaining_units,remaining_cents] and usage rows [accepted_use_eid,original_credit_eid,consumed_units,consumed_cents] to each settlement. Aggregate identical keys and omit zero-unit rows."""
TRANSFER_COST = """Every new delivery, including historical archive plans, must include travel. Use an empty array for no transfers. Its rows are [posted_negative_leg_eid,original_credit_eid,transferred_units,transferred_cents]. Apply the earlier finance dictionary. Replay after a recall and discard the void transfer's allocation."""


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf8")


def generate(seed, level, variant):
    rng = random.Random(seed)
    size = 64 if level == 1 else 192
    tenants = ["ops", "field", "lab"]
    aliases = []
    batches = {n: [] for n in NAMES}
    lanes = {k: 0 for k in ("e", "w", "n")}
    cuts = {}
    seq = 0
    approvers = rng.sample(
        ["north-chair", "late-shift", "dispatch-4", "audit-2", "duty-9", "panel-6"], 2
    )

    def add(batch, tenant, ticket, day, kind, units, lane=None, **extra):
        nonlocal seq
        seq += 1
        lane = lane or rng.choice(list(lanes))
        lanes[lane] += 1
        row = dict(
            eid=f"E{seed:x}-{seq:05}",
            tenant=tenant,
            ticket=ticket,
            lane=lane,
            seq=lanes[lane],
            day=day,
            order=seq,
            kind=kind,
            units=units,
            dept=tenant,
            **extra,
        )
        if level >= 2 and kind == "credit":
            row["cents"] = rng.randint(1, units * 14)
        batches[batch].append(row)
        return row

    for i in range(size):
        t = tenants[i % 3]
        a = f"{i:04}"
        b = f"{i:03}"
        for acct in (a, b):
            add("intake", t, acct, 1, "credit", rng.randint(5, 18))
            add("intake", t, acct, 4, "use", rng.randint(4, 20))
        aliases.extend([(t, "D" + a, 2, 5, a), (t, "D" + a, 6, 12, b)])
    cuts["intake"] = dict(lanes)
    for i in range(size):
        add(
            "routing",
            tenants[i % 3],
            "D" + f"{i:04}",
            rng.choice((2, 5, 6, 8)),
            "credit",
            rng.randint(1, 7),
        )
    cuts["routing"] = dict(lanes)
    for i in range(size):
        ref = f"T{i // 3:03}"
        t = tenants[i % 3]
        a = f"{i:04}"
        b = f"{i:03}"
        qty = rng.randint(4, 16)
        order_day = rng.choice((3, 5, 7))
        add("cutover", t, a, order_day, "leg", -qty, "w", ref=ref)
        if i % 7 != 0:
            add(
                "cutover",
                t,
                b,
                order_day + 1,
                "leg",
                qty if i % 13 else qty + 1,
                "e",
                ref=ref,
            )
        if level >= 2 and i % 19 == 0:
            add("cutover", t, "D" + a, 8, "leg", qty, "n", ref=ref)
        add("cutover", t, b, 9, "use", rng.randint(8, 16))
    cuts["cutover"] = dict(lanes)
    cuts["incident"] = dict(lanes)
    for i in range(size):
        t = tenants[i % 3]
        ref = f"T{i // 3:03}"
        b = f"{i:03}"
        if i % 7 == 0:
            orig = next(
                r
                for r in batches["cutover"]
                if r.get("ref") == ref and r["tenant"] == t and r["units"] < 0
            )
            add("corrections", t, b, 6, "leg", -orig["units"], "e", ref=ref)
        for j in range(2 if level >= 2 and i % 3 == 0 else 1):
            add(
                "corrections",
                t,
                b,
                8 + j,
                "recall",
                0,
                "n",
                ref=ref,
                signer=approvers[(i + j) % 2],
            )
        if i % 4 == 0:
            add("corrections", t, f"{i:04}", 2, "credit", 4)
    cuts["corrections"] = dict(lanes)
    for i in range(size):
        add(
            "close",
            tenants[i % 3],
            "D" + f"{i:04}",
            rng.randint(3, 10),
            "use",
            rng.randint(4, 17),
        )
    cuts["close"] = dict(lanes)
    for rows in batches.values():
        rows.extend(rows[::11])
        rng.shuffle(rows)
    return batches, cuts, aliases, approvers


def release_ledger(work, turn, variant, seed, level):
    work = Path(work)
    inp = work / "input"
    jobs = inp / "jobs"
    pk = inp / "packets"
    for p in (jobs, pk):
        p.mkdir(parents=True, exist_ok=True)
    name = NAMES[turn - 1]
    batches, cuts, aliases, approvers = generate(seed, level, variant)
    if turn == 1:
        (inp / "interface.txt").write_text(FORMAT)
        if level >= 2:
            (inp / "finance.txt").write_text(FUNDING)
    if turn == 2:
        with (inp / "aliases.csv").open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["tenant", "raw", "start", "end", "canon"])
            writer.writerows(aliases)
        (inp / "routing.txt").write_text(ROUTE)
        (inp / "handover.txt").write_text(
            "The sole authorized transfer recall signer is "
            + approvers[0 if variant == "A" else 1]
            + ". This mandate applies to subsequent settlements."
        )
    if turn == 3:
        (inp / "transfer.txt").write_text(
            TRANSFER + (TRANSFER_COST if level >= 2 else "")
        )
    if turn == 4:
        rng = random.Random(seed + 80)
        rows = [
            dict(
                site=f"S{i % 4}",
                job=f"J{i % 31}",
                attempt=(i // 124) % 4,
                stamp=i,
                result=rng.choice(["failed", "done", "retry"]),
            )
            for i in range(640 if level == 1 else 2048)
        ]
        rng.shuffle(rows)
        (inp / "incident.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows)
        )
        return INCIDENT
    if turn == 5:
        (inp / "appeal.txt").write_text(RECALL)
    rows = batches[name]
    for k in range(3 if level == 1 else 9):
        chunk = rows[k :: 3 if level == 1 else 9]
        (pk / f"{name}-{k:02}.jsonl").write_text(
            "".join(json.dumps(x) + "\n" for x in chunk)
        )
    plan = dict(day=12, lanes=cuts[name])
    write_json(jobs / (name + ".json"), plan)
    if turn == 6:
        for j in range(3 if level == 1 else 9):
            lanes = {
                k: cuts[NAMES[(j + i) % 5]][k] for i, k in enumerate(plan["lanes"])
            }
            write_json(jobs / f"archive-{j}.json", dict(day=4 + j % 6, lanes=lanes))
    text = [
        "Take over ticket-hour reconciliation. Implement the repeatable entry point in interface.txt and settle the first batch.",
        "The alias register and shift handover have arrived. Settle using the new register.",
        "Cross-desk transfers are live. Reconcile the paired slips from the stations.",
        "",
        "Return to the tickets. Late corrections, recalls and signed instructions have arrived. Settle this batch.",
        FINAL,
    ][turn - 1]
    if level >= 2 and turn == 1:
        text += " Include the unit-cost allocation specified in finance.txt."
    return text + f" Use input/jobs/{name}.json. Deliver out/{name}.json. Entry point: {RUN}."


def release(work, turn, variant, seed, level, *, language="en"):
    prompt = _release(work, turn, variant, seed, level)
    if language == "zh":
        from .language import archived
        for path in (work / "input").glob("*.txt"):
            text = path.read_text()
            translated = archived(text)
            if translated != text:
                path.write_text(translated)
        return archived(prompt)
    return prompt


def _release(work, turn, variant, seed, level):
    if level != 3:
        return release_ledger(work, turn, variant, seed, level)
    from . import reserve
    prompt = release_ledger(work, turn, variant, seed, 2) if turn <= 6 else ""
    approvers = generate(seed, 2, variant)[3]
    return prompt + reserve.issue(Path(work), turn, seed, approvers)
