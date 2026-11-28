"""Replay the separate customer rights register from immutable desk receipts."""

import csv
import re
from ..office import attachment, events
from ..quota.desk import parse
from .records import BANK, SUBJECT, HEADER, DAYS, children


def ledger(run, day):
    active = {c for c, *_ in children()}
    balances = {}
    replies = {}
    for e in events(run, day):
        if e["recipient"] != BANK:
            continue
        ack = []
        replies[e["receipt"]] = ack
        try:
            if e["turn"] not in DAYS or e["subject"] != SUBJECT:
                raise ValueError("办理日或主题不符合")
            rows = parse(attachment(run, e), HEADER)
            if not rows:
                raise ValueError("空清册")
        except (csv.Error, ValueError) as exc:
            ack.append({"状态": "退回", "原因": str(exc)})
            continue
        for c, a, b in rows:
            if c not in active or not all(
                re.fullmatch(r"[0-9]{1,8}", v) for v in (a, b)
            ):
                ack.append({"子单": c, "状态": "退回", "原因": "编号或席数无效"})
            else:
                value = {"子单": c, "旧约席": int(a), "承继席": int(b)}
                balances[e["turn"], c] = value
                ack.append({**value, "状态": "受理"})
    return balances, replies
