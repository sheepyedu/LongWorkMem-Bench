"""Quarter-end installation risk and posted mutual insurance calls."""

from random import Random
from functools import lru_cache
from . import bridge
from .. import schedules as sc

NOTE = """## A note from Treasury about our insurance calls

Starting at R4 we also put cash behind installation risk. File a top-level object named cover with the seven house names as keys and this close's movements as signed whole dollars. This is separate from the branch deposits. Every house participates, whether or not it took a particular branch.

At R4 insure all seven collection jobs released at R3. At R5 revisit those seven and include the seven released at R4. We're on risk even for a failed sale. Each release has its own invoice. Use its full production count under the normal lot rules, including earlier registers. For insurance only, apply the survey adjustments we've signed by this close. A survey replaces one lot's unit count, preserving its status. Use the latest signed count for that lot and leave all other lots alone. It does not reopen a customer bill.

For each job multiply the corrected accepted units by the executed tariff. Deduct the posted offset and three quarters of the credit actually transferred to that job, rounding that three-quarter deduction down to whole dollars first. Count each actual transfer once, including a late signature on an older release. Stop at yesterday's close. An unexecuted instruction contributes no credit. Floor the resulting exposure at zero. No face-value cap applies to this insurance base.

The treaty register connects a house and WC account to a certificate. For each job use the most recently signed endorsement available today whose inclusive range covers the job's release number, even if that endorsement was signed later. A zero rate suspends cover. Multiply that job's exposure by this rate in basis points, divide by 10,000 and round up to a whole dollar per job. Add the results for each house and deduct what that house actually holds in the Insurance cash book. Post only the difference. A negative movement is a refund. Unpaid calls leave cash unchanged.
"""
PAPERS = """ At R4 and R5 also include the earlier jobs now due for insurance. Under each receivable job number give account, units (after signed surveys), rate, offset and applied (actual customer credit). Under each house name give held (insurance cash) and rates (a map from each insured job number to its applicable basis points)."""


def parse(rows, w, banks):
    if (
        not isinstance(rows, dict)
        or (w < 4 and rows)
        or not set(rows) <= set(banks)
        or any(type(x) != int or abs(x) > 100000000 for x in rows.values())
    ):
        raise ValueError("File cover at R4 or R5 only, by house in integer USD.")
    return rows


@lru_cache
def issues(banks):
    rng = Random(126301)
    papers = rng.sample(range(1700, 9500), 49)
    reg = []
    endorse = []
    survey = []
    for h in banks:
        for i in range(7):
            c = f"TR-{papers.pop()}"
            reg.append((h, sc.account(i), c))
            endorse.append((1, c, 3, 4, "signed", rng.randrange(29, 507)))
            for n in range(2, 6):
                lo, hi = rng.choice([(3, 3), (4, 4), (3, 4)])
                if rng.randrange(4):
                    endorse.append(
                        (
                            n,
                            c,
                            lo,
                            hi,
                            "signed",
                            rng.choice(
                                [
                                    0,
                                    rng.randrange(35, 498),
                                    rng.randrange(120, 385),
                                    rng.randrange(72, 553),
                                ]
                            ),
                        )
                    )
                endorse.append((n, c, lo, hi, "draft", rng.randrange(160, 515)))
    for i, release in sc.CHILD.values():
        x = sc.notice(i, release)
        # Earlier lots and later register lines have different effective dates.
        eligible = [(k, z) for k, z, t in x.units[12:30] if t == "accepted"]
        other = [(k, z) for k, z, t in x.units if t != "accepted"]
        for n in range(release + 1, 6):
            for k, z in (eligible[0], eligible[n - 3], other[0]):
                if not (n == 5 and k == eligible[0][0] and i % 2 and release == 3):
                    survey.append((n, x.key, k, "signed", z + rng.randrange(1, 11)))
                survey.append((n, x.key, k, "draft", z + rng.randrange(11, 28)))
    for v in (reg, endorse, survey):
        rng.shuffle(v)
    return reg, endorse, survey


def attach(w, receipts, past, banks, table, facts, paths):
    reg, ed, sur = issues(tuple(banks))
    table(1, "Treaty", "house,account,certificate", reg)
    for n in range(1, w + 1):
        table(
            n,
            "Endorsements",
            "issue,certificate,from_release,through_release,status,bp",
            [r for r in ed if r[0] == n],
        )
        if n >= 4:
            table(
                n,
                "Surveys",
                "issue,job,lot,status,units",
                [r for r in sur if r[0] == n],
            )
    if w < 4:
        return

    def line(row):
        return ",".join(map(str, row))

    opening = [(w, h, sum(r.get(h, 0) for r in past)) for h in banks]
    table(w, "Insurance cash", "close,house,held", opening)
    mapping = {(h, a): c for h, a, c in reg}
    for _, h, held in opening:
        facts[h] = dict(held=held, rates={})
        paths[h] = {"cash": line((w, h, held))}
    for d, (i, j) in sc.CHILD.items():
        if j >= w:
            continue
        x = sc.notice(i, j)
        key = x.key
        acc = sc.account(i)
        postings = [
            r["schedule_transfer"]["credit_usd"]
            for day in range(j, w)
            for r in receipts[f"R{day}"]["settlement"]["deals"]
            if r["deal_id"] == d
            and r["status"] == "signed"
            and "schedule_transfer" in r
        ]
        if len(postings) > 1:
            raise ValueError("Duplicate release transfer")
        paid = sum(postings)
        selected = {}
        for r in sorted(sur):
            if r[0] <= w and r[1] == key and r[3] == "signed":
                selected[r[2]] = r
        count = sum(
            selected[k][4] if k in selected else z
            for k, z, status in x.units
            if status == "accepted"
        )
        facts[key] = dict(
            account=acc, units=count, rate=x.rate, offset=x.offset, applied=paid
        )
        c = 100 + 30 * (j - 3) + i * 3
        doc = bridge.evidence()
        paths[key] = dict(
            identity=[doc[f"RX-{c+1}"], doc[f"DOE-{c}"]],
            applied=list(range(j, w)),
            rate=[doc[f"TT-{c+7}"], doc[f"SC-{c+6}"]],
            offset=doc[f"OS-{c+9}"],
            units=[
                row for u in range(8) for row in doc[f"US-{c*20+u}"].splitlines()[1:-1]
            ]
            + [
                line(selected[k])
                for k, z, s in x.units
                if s == "accepted" and k in selected
            ],
        )
        for h in banks:
            cert = mapping[h, acc]
            latest = max(
                r
                for r in ed
                if r[1] == cert and r[0] <= w and r[2] <= j <= r[3] and r[4] == "signed"
            )
            facts[h]["rates"][key] = latest[-1]
            paths[h][key] = [line((h, acc, cert)), line(latest)]


def solve(facts, banks):
    out = {}
    for h in banks:
        if h not in facts:
            continue
        need = [[h, "cash"]]
        amount = -facts[h]["held"]
        for job, bp in sorted(facts[h]["rates"].items()):
            x = facts[job]
            need.extend([[h, job], [job, "identity"]])
            if not bp:
                continue
            need.extend([[job, k] for k in ["units", "rate", "offset", "applied"]])
            base = max(
                0, x["units"] * x["rate"] - x["offset"] - (3 * x["applied"] // 4)
            )
            amount += (base * bp + 9999) // 10000
        out[h] = dict(need=need, expected=amount)
    return out
