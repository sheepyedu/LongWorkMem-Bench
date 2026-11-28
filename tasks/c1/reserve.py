"""Transient signed desk instructions and the reopened guarantee ledger (level 3)."""

import csv
import json
import random

DESKS = ("ops", "field", "lab")
BANDS = ("red", "blue", "green", "gold")
STAGES = (1, 3, 4)
CUTS = (3, 6, 9)
NOTICE = "guarantee-window.csv"
FORMAT = """Guarantees have a separate ledger. Use the three earlier notices in their original versions. For each (desk,band), select the latest start at or before the request day. The end date is inclusive. A new notice permanently supersedes its predecessor; expiry never revives an earlier notice.
In priority order, missing or expired authority is expired, an incorrect channel is channel, and an incorrect shift signer is signature. For each cutoff replay independently from an empty ledger. Process requests with day<=cut by (day,seq); apply each id once. After eligibility checks, if the group's cumulative posted amount plus this request exceeds the effective limit, mark the entire request capacity; otherwise mark it posted. Carry posted balances across notices and do not claw back earlier amounts when a limit falls. Only posted amounts change balances. Report a decision for every visible request. The signer was authorized in the second shift's handover and is not reissued here.
Run python3 project/reserve.py INPUT_DIR OUTPUT_JSON and read INPUT_DIR/guarantees.jsonl. Do not hard-code paths or request IDs. Deliver out/guarantee.json with decisions rows [cut,id,disposition], posted rows [cut,desk,band,id,amount] and balance rows [cut,desk,band,cumulative_posted_amount] for groups with a successful posting. The cutoffs are 3, 6 and 9. Row order is immaterial."""


def notices(seed):
    rng = random.Random(seed + 550131)
    table = {}
    for stage in STAGES:
        entries = []
        for i, desk in enumerate(DESKS):
            for j, band in enumerate(BANDS):
                if stage == 3 and (i + j) % 3 == 0 or stage == 4 and (i + j) % 2 == 0:
                    continue
                start = {1: 1, 3: 4, 4: 7}[stage]
                entries.append(
                    dict(
                        desk=desk,
                        band=band,
                        start=start,
                        end=rng.choice((start + 1, 9, 10)),
                        channel=rng.choice(("dock", "mail", "counter")),
                        limit=rng.randrange(22, 62),
                    )
                )
        table[stage] = entries
    return table


def requests(seed, authority, other, batch):
    rng = random.Random(seed * 103 + batch + 538)
    rows = []
    for seq in range(1, 721):
        rows.append(
            dict(
                id=f"G{batch}-{seq:04}",
                seq=seq,
                day=rng.randint(1, 9),
                desk=rng.choice(DESKS),
                band=rng.choice(BANDS),
                channel=rng.choice(("dock", "mail", "counter")),
                signer=rng.choice((authority, other)),
                amount=rng.randrange(1, 22),
            )
        )
    rows.extend(rows[::17])
    rng.shuffle(rows)
    return rows


def issue(work, turn, seed, approvers):
    inp = work / "input"
    notice = inp / NOTICE
    notice.unlink(missing_ok=True)
    if turn in STAGES:
        rows = notices(seed)[turn]
        with notice.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        return " The guarantee desk has issued a group authorization in input/guarantee-window.csv for this shift only. Keep each version, its effective dates, channel and limit for historical requests."
    if turn == 7:
        (inp / "guarantee-contract.txt").write_text(FORMAT)
        (inp / "guarantees.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in requests(seed, *approvers, batch=0))
        )
        return "The guarantee desk has reopened. Use the earlier notices and shift signer to settle all three historical cutoffs under input/guarantee-contract.txt and deliver a repeatable entry point."
    return ""
