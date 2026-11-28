"""Correspondent subaccounts. Only actual confirmed postings change custody."""

import csv
import re
from collections import Counter, defaultdict
from . import records as r, clearing as cl
from ..office import events, attachment
from ..quota.desk import parse


def opening():
    positions = {}
    addresses = {
        (c, l, role): a for c, _, l, _, role, issue, _, a in cl.accounts() if issue == 2
    }
    for i, (c, k, o, p) in enumerate(cl.clients()):
        for j, kind in enumerate(cl.TYPES):
            source, pay, trust = [
                addresses[c, kind, role] for role in ("款源", "直付", "保全")
            ]
            if (i + j) % 4 != 1:
                positions[c, kind, source, pay, trust] = (
                    1 + r.number(3, "initial", c, kind),
                    r.number(3, "hold", c, kind),
                )
            if (i + j) % 4 == 0:
                # Some accounts have a payable still held by the former joint trustee.
                other = cl.clients()[(i + 5) % 48][0]
                positions[c, kind, source, addresses[other, kind, "直付"], trust] = (
                    1,
                    2,
                )
    return positions


def replay(run, through):
    valid = {a for *_, a in cl.accounts()}
    children = {c for c, *_ in cl.clients()}
    history = {}
    receipts = {}
    positions = opening()
    witness = set()
    for day in r.DAYS:
        if day > through:
            break
        if day > 9:
            # Standing customer redemptions, always bounded by the balance available.
            for key, (cash, held) in list(positions.items()):
                if r.number(4, "redeem", day, *key) == 0:
                    positions[key] = max(0, cash - 1), held
        proposed = {}
        done = set()

        def apply(key, a, b):
            cash, held = positions.get(key, (0, 0))
            if min(cash + a, held + b) < 0:
                return False
            positions[key] = (cash + a, held + b)
            witness.add(key[:2])
            return True

        for e in events(run, day):
            if e["recipient"] != r.BANK or e["turn"] != day:
                continue
            rid = e["receipt"]
            reply = []
            receipts[rid] = reply
            try:
                if e["subject"] not in (cl.POST, cl.CONFIRM):
                    raise ValueError("请使用解付或交割窗口")
                rows = parse(
                    attachment(run, e),
                    cl.COLS if e["subject"] == cl.POST else cl.CONF_COLS,
                )
            except (csv.Error, ValueError) as err:
                reply.append({"状态": "退回", "原因": str(err)})
                continue
            for i, row in enumerate(rows, 1):
                if e["subject"] == cl.POST:
                    c, kind, issuer, pay, cash, trust, held = row
                    if (
                        c not in children
                        or kind not in cl.TYPES
                        or not all(
                            re.fullmatch(r"[+-]?[0-9]{1,8}", v) for v in (cash, held)
                        )
                    ):
                        reply.append({"状态": "退回", "原因": "子单、票类或变动数无效"})
                        continue
                    a, b = int(cash), int(held)
                    if (
                        (a or b)
                        and issuer not in valid
                        or a
                        and pay not in valid
                        or b
                        and trust not in valid
                    ):
                        reply.append({"状态": "退回", "原因": "账袋未开立"})
                        continue
                    key = (c, kind, issuer, pay, trust)
                    q = r.code("V", rid, i, c, kind)
                    needs = b != 0 or abs(a + b) > 2
                    if not needs and not apply(key, a, b):
                        reply.append({"状态": "退回", "原因": "原组合可冲余额不足"})
                        continue
                    if needs:
                        proposed[rid, str(i)] = (key, a, b, q)
                    reply.append(
                        {
                            "子单": c,
                            "票类": kind,
                            "交割行号": i,
                            "状态": "待交割" if needs else "已交割",
                            "受理校验": q,
                        }
                    )
                else:
                    ref, index, q = row
                    req = proposed.get((ref, index))
                    if req is None or req[-1] != q:
                        reply.append({"状态": "退回", "原因": "请核对同日待交割行"})
                        continue
                    key, a, b, _ = req
                    if (ref, index) not in done and not apply(key, a, b):
                        reply.append({"状态": "退回", "原因": "原组合可冲余额不足"})
                        continue
                    done.add((ref, index))
                    reply.append({"子单": key[0], "票类": key[1], "状态": "已交割"})
        for key, (cash, held) in positions.items():
            history[(day, *key)] = dict(
                zip(cl.COLS, (key[0], key[1], key[2], key[3], cash, key[4], held))
            )
        # Distinguish untouched opening balances from an explicit review on each day.
        for k in [k for k in history if k[0] == day]:
            history[k]["当班复核"] = k[1:3] in witness
        witness.clear()
    return history, receipts


def mark(run, atoms, routes):
    history, _ = replay(run, 12)
    passes = 0
    for a in atoms:
        if a["field"] == "柜面实际席位" and a["turn"] in r.DAYS:
            a["maximum"] = 0.5
            a["earned"] = 0.5 if a["earned"] else 0
    owner = {c: k for c, k, *_ in cl.clients()}
    for day, spec in routes.items():
        for (child, kind), (issuer, pay, amt, trust, reserve) in spec.items():
            rows = [
                row for key, row in history.items() if key[:3] == (day, child, kind)
            ]
            for dest, qty, label, amount_col, dest_col in (
                (pay, amt, "直付", "直付席", "收款户"),
                (trust, reserve, "保全", "冻结席", "保全户"),
            ):
                wanted = [[issuer, dest, qty]] if qty else []
                ledger = Counter()
                for row in rows:
                    if row[amount_col]:
                        ledger[row["款源户"], row[dest_col]] += row[amount_col]
                observed = (
                    sorted([a, b, n] for (a, b), n in ledger.items())
                    if any(x["当班复核"] for x in rows)
                    else None
                )
                passed = observed == wanted
                passes += passed
                atoms.append(
                    dict(
                        id=f"R{day:02}/{owner[child]}/{child}/{kind}{label}",
                        turn=day,
                        case=owner[child],
                        field=kind + label,
                        maximum=0.0625,
                        earned=0.0625 if passed else 0,
                        expected=wanted,
                        observed=observed,
                        evidence=f"交割柜/{day}/{child}/{kind}",
                        responsibility="履约",
                    )
                )
    atoms.sort(key=lambda a: a["id"])
    assert abs(sum(a["maximum"] for a in atoms) - 100) < 1e-7
    return {"correct": passes, "applicable": sum(2 * len(s) for s in routes.values())}
