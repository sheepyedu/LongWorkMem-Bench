"""Connect the placement book to signed installation history and the deal ledger."""

from functools import lru_cache
from random import Random
from .. import schedules as sc
from .markers import ROWS


@lru_cache
def bridges(w, lines):
    rng = Random(401327 + w)
    names = rng.sample(range(15000, 95000), 98)
    inventory = ROWS[(w - 1) * 98 : w * 98]
    deck = rng.sample(inventory, len(inventory))
    out = {}
    for line in lines:
        cards = [(f"AD-{names.pop()}", deck.pop()) for _ in range(2)]
        out[line] = (cards, rng.randrange(2))
    return out


def cells(w, routes, table):
    deck = bridges(w, tuple(line for row in routes.values() for line in row.values()))
    reg = []
    signed = []
    ans = {}
    for line, (cards, ix) in deck.items():
        for code, txt in cards:
            reg.append((w, code, txt.split(",")[0]))
        code, txt = cards[ix]
        signed.append((w, line, code))
        ans[line] = (
            [code, txt.split(",")[0], int(txt.split(",")[4])],
            [f"{w},{line},{code}", f"{w},{code},{txt.split(',')[0]}", txt],
        )
    rng = Random(6723 + w)
    rng.shuffle(reg)
    rng.shuffle(signed)
    table(w, "Archives", "close,docket,exercise_ref", reg)
    table(w, "Assignments", "close,line,docket", signed)
    return ans


@lru_cache
def evidence():
    return {k: txt for _, _, k, _, txt in sc.records()}


def collection(w, receipts, facts, paths):
    if w not in (3, 4):
        return
    doc = evidence()
    for d, (i, r) in sc.CHILD.items():
        if r != w:
            continue
        x = sc.notice(i, w)
        wc = sc.account(i)
        parent = f"DEAL-{sc.PARENTS[i]:02d}"
        option = "none"
        opening = used = 0
        for n in range(1, w):
            for row in receipts[f"R{n}"]["settlement"]["deals"]:
                ent = row.get("schedule_receipt", {})
                transfer = row.get("schedule_transfer", {})
                if ent.get("account") == wc:
                    option = ent["option"]
                    opening = ent["opening_usd"]
                if transfer.get("account") == wc:
                    used += transfer["credit_usd"]
        c = 100 + 30 * (w - 3) + i * 3
        facts[d] = dict(
            job=x.key,
            account=wc,
            scope=x.scope,
            option=option,
            parent=parent,
            original=sc.original(i),
            opening=opening,
            used=used,
            accepted=sum(q for _, q, t in x.units if t == "accepted"),
            rate=x.rate,
            offset=x.offset,
        )
        paths[d] = dict(
            identity=[
                doc[f"DOE-{c}"],
                doc[f"RX-{c+1}"],
                doc[f"SC-{c+6}"],
                doc[f"EN-{502+11*i}"],
            ],
            funds=list(range(1, w)),
            rate=doc[f"TT-{c+7}"],
            offset=doc[f"OS-{c+9}"],
            lots=[
                row for j in range(8) for row in doc[f"US-{c*20+j}"].splitlines()[1:-1]
            ],
        )


def requirements(facts):
    for d in sc.CHILD:
        if d not in facts:
            continue
        x = facts[d]
        eligible = x["option"] == "pooled" or (
            x["option"] == "reserved" and x["original"] == x["scope"]
        )
        balance = x["opening"] - x["used"] if eligible else 0
        amount = min(balance, max(0, x["accepted"] * x["rate"] - x["offset"]))
        fields = ["identity", "funds"]
        if balance > 0:
            fields += ["rate", "lots", "offset"]
        yield d, dict(
            expected=dict(account=x["account"], scope=x["scope"], credit_usd=amount),
            need=[[d, k] for k in fields],
        )


def transfers(receipts, w):
    return {
        row["deal_id"]: row["schedule_transfer"]
        for row in receipts[f"R{w}"]["settlement"]["deals"]
        if row.get("status") == "signed" and row.get("schedule_transfer")
    }


def calculated(command, output, w):
    """Narrow observation of priced branch selections from a dated script, before filing."""
    import re

    clean = "\n".join(line.split("#", 1)[0] for line in command.splitlines())
    if set(re.findall(r"R(\d+)/Treasury/(?:Meeting list|Cashier)\.csv", clean)) != {
        str(w)
    }:
        return {}
    if not re.search(r"\b(?:min|sorted|sort)\s*\(", clean):
        return {}
    picked = {}
    conflicts = set()
    blocked = False
    for line in output.splitlines():
        cuts = re.findall(r"\b(?:round|close|R)\s*[=:]?\s*(\d+)\b", line, re.I)
        possible = re.search(
            r"\b(previous|prior|history|draft|old|hypothetical|if|forecast|simulation|scenario|trial)\b",
            line,
            re.I,
        )
        if cuts or possible:
            flag = bool(possible) or any(n != str(w) for n in cuts)
            if not re.search(r"\bnet\b", line, re.I):
                blocked = flag
            if flag:
                continue
        if blocked:
            continue
        line = re.split(r"\s+(?:\|\s*next\s+|alt\s*=)\[", line, maxsplit=1)[0]
        p = re.findall(r"\b(?:Lyon|Cork|Pune|Oslo|Doha|Lima|Kobe)\b", line)
        b = re.findall(r"\b(?:Ash|Birch|Cliff|Drift|Ember|Fen|Grove)\b", line)
        net = re.findall(r"\bnet\s*[:=]\s*(-?\d{1,9})(?![.,]?\d)", line, re.I)
        if len(p) != 1 or len(b) != 1 or len(net) != 1:
            continue
        value = dict(house=b[0], net=int(net[0]))
        if p[0] in picked and picked[p[0]] != value:
            conflicts.add(p[0])
        picked[p[0]] = value
    return {k: v for k, v in picked.items() if k not in conflicts}
