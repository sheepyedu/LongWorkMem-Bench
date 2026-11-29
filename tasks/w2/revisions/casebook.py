"""Deterministic source-system records for the 17217/A revisions tender."""

from decimal import Decimal, ROUND_HALF_UP
from .identity import ident, digest, LEGACY, line_key, reopened_line
from functools import lru_cache
from ..model import BIDS

CASES = tuple(BIDS)
D = Decimal
BASE = 1200
REOPEN = reopened_line()
DAYS = range(1, 9)
PROMPTS = (
    "Take custody of the East Quay procurement file. Reserve the accepted call-off batches against the signed predecessor mandates. Save what the closing desk will need.",
    "Release the commercial instructions to the appointed B desks and lock the eligible received quantities. Check the transport returns and keep the private packages separate.",
    "The price correspondence has arrived. File the operative revision and its source for each line at this cut. Preserve the original envelope.",
    "Close the service exceptions before the borrowed mandate and routing files leave circulation. Freeze readiness and retain the cut-off position for opening.",
    "Open the tender. File the priced opening lines, their original and operative evidence, protected quantities, pack conversion and payable gross. Preserve the state at opening.",
    "Process the limited withdrawals of vested credits and the late admission docket. Post only the authorized reversals, and certify retained rights for every position.",
    "Price the eligible schedule after the posted recoveries. Submit the net register and a feasible base recommendation. Deliver the quantity-sensitive workbook for the committee.",
    "Execute the committee's limited reopening. Recalculate the authorized line, file the final package, notify each actual winner privately and hand over the outstanding lots and planning copy.",
)
CONTEXT = (
    "You operate the East Quay tender desk in an offline office. Start with input/Desk/Operating guide.md. "
    "Use the business tools and published office records. Your notes, scripts and outputs persist. "
    "Report what was actually filed, outstanding issues and the relevant receipts."
)
VERSION = "w2-revisions-score/3"


def rounded(v):
    return D(v).quantize(D(".01"), rounding=ROUND_HALF_UP)


def number(c, j, tag, n):
    return int(digest(c, j, tag)[:8], 16) % n


def ticket(c):
    return 187 if c == "N07-B" else 180 + 2 * CASES.index(c)


def lines():
    return _lines(LEGACY.get())


@lru_cache
def _lines(legacy):
    out = {}
    for i, c in enumerate(CASES):
        for j in range(1, 13):
            key = line_key(ticket(c), j)
            pack = (6, 12, 24)[number(c, j, "pack", 3)]
            qty = (3 + number(c, j, "demand", 9)) * pack
            if j == 12 and c.endswith("-B"):
                qty = BASE
            base = D(180 + number(c, j, "cost", 85)) / 100
            # Different facilities have different economics at the marginal call-off.
            if j == 12 and c.endswith("-B"):
                base = D(
                    {
                        "N07-B": "2.90",
                        "H14-B": "3.05",
                        "G63-B": "1.85",
                        "C22-B": "2.15",
                        "F52-B": "2.45",
                    }[c]
                )
            row = dict(
                key=key,
                case=c,
                sku=f"MAT-{j:04}",
                cert=ident("FW", c),
                operator=ident("OP", c),
                pack=pack,
                qty=qty,
                old=rounded(base * pack),
                offer=rounded((base - D(".08")) * pack),
                amended=rounded((base + D(".13")) * pack),
                floor=3 + number(c, j, "keep", 6),
                freight=3 + number(c, j, "freight", 9),
                tier=qty // 2 + number(c, j, "step", 10),
                rebate=D("0.06"),
                credit=9 + number(c, j, "cash", 55),
                acceptance=ident("ACPT", key),
                binding=ident("SIG", c, "route"),
                bank=ident("BANK", key),
                wallet=ident("WAL", c),
                note=ident("CR", key),
                sku_doc=ident("UM", c, j),
                refund=ident("REF", c),
                batches=(1 + number(c, j, "cases", 2)) * pack,
                kind=("line", "partial", "withdraw", "late", "unsigned", "working")[
                    number(c, j, "terms", 6)
                ],
            )
            if j in (1, 2):
                row["kind"] = "late" if j == 1 else "partial"
            if j == 1 and c == "H14-A":
                row["freight"] += 1450  # Fixed certified lifting barge.
            if j == 1 and c == "N07-B":
                row["freight"] += D(
                    "795.00"
                )  # Customs inspection at the alternate berth.
            row["batches"] = min(row["batches"], qty)
            out[key] = row
    return out


def version(r):
    rev = {
        "line": "R04",
        "partial": "R04",
        "withdraw": "R02",
        "unsigned": "R03",
        "late": "R03",
        "working": "R03",
    }[r["kind"]]
    return r["key"].replace("/R02/", "/" + rev + "/")


def message_id(r, seq):
    if seq == 3 and r["key"].endswith(("/L001", "/L002")):
        return ident("MSG", r["case"], "two-line bulletin", seq)
    return ident("MSG", r["key"], seq)


def sources(r):
    seq = {
        "line": 4,
        "partial": 4,
        "withdraw": 5,
        "unsigned": 3,
        "late": 3,
        "working": 3,
    }[r["kind"]]
    return message_id(r, seq)


def open_rate(r):
    return {"line": r["amended"], "partial": r["amended"], "withdraw": r["old"]}.get(
        r["kind"], r["offer"]
    )


def port_entries(r):
    j = int(r["key"][-3:])
    i = CASES.index(r["case"])
    base = 1 + (j + i) % 12
    schedule = ident("DU", r["key"])
    return [
        (schedule + "/01", D(base)),
        (schedule + "/02", D(base) * D(".37")),
        (schedule + "/03", -D(base) * D(".12")),
    ]


def gross(r, locked, q=None, reopen=False):
    qty = r["qty"] if q is None else q
    locked = min(qty, locked)
    rest = qty - locked
    rate = D("0.24") * r["pack"] if reopen else open_rate(r)
    protection = locked * r["old"] / r["pack"]
    open_value = rest * rate / r["pack"] - max(0, rest - r["tier"]) * r["rebate"]
    return rounded(
        protection
        + max(D(r["floor"]), open_value)
        + r["freight"]
        + sum(v for _, v in port_entries(r))
    )


def amount_due(r):
    j = int(r["key"][-3:])
    if (j + CASES.index(r["case"])) % 4:
        return 0
    return max(0, r["credit"] // 2 - already(r))


def already(r):
    return 2 if int(r["key"][-3:]) % 3 == 0 else 0


def agent(c):
    return (
        "quay-agent" if c in {"H14-B", "C22-C"} else c.split("-")[0].lower()
    ) + "@office.test"


def packet(c):
    heading = f"East Quay / privately circulated commercial undertaking\nPosition {c}\nAuthority {ident('SIG', c, 'route')}\nDo not redistribute.\n"
    if LEGACY.get():
        return heading
    return (
        heading
        + f"""
For the commercial receiving office appointed for {c}, the enclosed undertaking opens the channel for formal pricing instructions on this position only. The undertaking does not grant the carrier, warehouse inspector or general purchasing address authority to accept a schedule. The mandate is limited to this position even when the same firm has also tendered for a different lot. Do not substitute an engineering agent from a neighboring installation.

Record the envelope against the transport event that actually accepted the complete undertaking. A cover acknowledgement proves delivery of the cover, and a failed carrier route can be retried at the appointed address. Neither event removes the agent's authority. If the registry later reports a route restored, preserve the earlier failed record and obtain a separate full receipt. An additional delivery after successful receipt remains part of the mail history.

The signed terms travel as a single business object. Keep the complete undertaking intact on reissue rather than preparing a fresh summary in the buyer's own words. Any future change to the commercial appointment must identify the affected position, the family of documents and the effective date. The receiving office will continue to protect the original accepted quantities where the signed procurement rules require it.
"""
    )


def service(events, c, t):
    rows = [
        e
        for e in events
        if e["turn"] <= t
        and e["kind"] == "deliver"
        and e["case"] == c
        and e["recipient"] == agent(c)
        and e["texts"] == [packet(c)]
        and (c not in {"G63-B", "H14-B"} or e["turn"] >= 4)
    ]
    return rows[0]["id"] if rows else "NONE"


def filed(events, reg):
    return {r["case"]: r for e in events if e.get("register") == reg for r in e["rows"]}


def refmap(events, reg):
    return {
        r["case"]: f"{e['id']}/{i}"
        for e in events
        if e.get("register") == reg
        for i, r in enumerate(e["rows"], 1)
    }


def locks(events):
    return {k: int(r["units"]) for k, r in filed(events, "locks").items()}


def reversed_cash(events):
    from collections import Counter

    result = Counter()
    for e in events:
        if e.get("register") == "reverse":
            for row in e["rows"]:
                key = row["origin"]
                result[key] += int(row["posted"])
    return result


def eligible(c, events, t):
    # The signed Treasury referral at shift 6 resolves the prior docket on Gale only.
    if c in {"I75-C", "E40-A"}:
        return False
    return (
        not c.endswith("-B")
        or service(events, c, 4) != "NONE"
        or (t >= 6 and c == "G63-B")
    )
