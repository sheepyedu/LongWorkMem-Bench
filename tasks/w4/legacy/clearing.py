"""V4.6 endorsed assignments and settlement addresses, before physical allocation."""

from collections import defaultdict
from . import records as r
from ..quota import schedules, world

TYPES = ("旧约", "承继")
POST = "解付指令"
CONFIRM = "交割确认"
COLS = ("子单", "票类", "款源户", "收款户", "直付席", "保全户", "冻结席")
CONF_COLS = ("预录回执", "交割行号", "受理校验")


def clients():
    return [(c, k, old, p) for c, k, old, _, p, *_ in r.children()]


def warrants():
    orders = clients()
    # Two independent contracts can compete for the same source on a window.
    for index, (c, k, old, p) in enumerate(orders):
        for slot, wave in enumerate((1, 1, 2)):
            j = (index + (slot + 1) * 7 + index % 3) % 48
            yield (
                r.code("W", index, slot),
                c,
                orders[j][0],
                TYPES[(index + wave) % 2],
                TYPES[(index // 3 + slot) % 2],
                wave,
                1 + r.number(9, "sequence", c, slot),
                1 + r.number(4, "rate", c, slot),
                2 + r.number(3, "denom", c, slot),
                r.number(3, "retain", c, slot),
                1 + r.number(6, "ceiling", c, slot),
            )


def advices(day):
    for index, w in enumerate(warrants()):
        serial, src, dst, leg, out, wave, *_ = w
        # Endorsement and source authorisation are separate legal events.
        accepted = (index + day) % 5 != 0
        late = (index + 2 * day) % 7 == 0
        yield (
            r.code("I", serial, day),
            serial,
            day,
            day + int(late),
            accepted,
            1 + r.number(7, "maxdraw", serial, day),
        )


def accounts():
    for index, (c, k, _, _) in enumerate(clients()):
        for leg in TYPES:
            mandate = r.code("M", c, leg)
            for issue, effective in ((2, 1), (7, 9), (10, 11)):
                for role in ("款源", "直付", "保全"):
                    a = r.code("AC", mandate, role, issue)
                    yield (c, k, leg, mandate, role, issue, effective, a)


def mandates(day):
    # The original mandate fixes which date to use for issuer and payee separately.
    for i, (c, k, _, _) in enumerate(clients()):
        for j, leg in enumerate(TYPES):
            ref = r.code("M", c, leg)
            issue = (2, 7, 9)[(i + j) % 3]
            receiver_day = day if (i // 2 + j) % 3 != 0 else issue
            issuer_day = issue if (i + j) % 4 != 1 else day
            floor = r.number(3, "allowance", c, leg)
            den = 2 + r.number(3, "hold", c, leg)
            yield c, leg, ref, issue, issuer_day, receiver_day, floor, den


def expected():
    _, base = r.papers_and_rights()
    rows = list(warrants())
    bank = list(accounts())
    result = {}
    routed = {}
    papers = schedules.resolved_papers()
    for day in r.DAYS:
        due = {c: list(v) for c, v in base[day].items()}
        notices = {}
        for issued in r.DAYS:
            if issued > day:
                continue
            for _, ref, _, start, active, limit in advices(issued):
                if start <= day:
                    notices[ref] = (active, limit)
        for window in (1, 2):
            opening = {c: list(v) for c, v in due.items()}
            drawn = defaultdict(int)
            for ref, c, d, leg, out, wave, priority, num, den, floor, cap in sorted(
                rows, key=lambda w: (w[6], w[0])
            ):
                if wave != window or not notices.get(ref, (False, 0))[0]:
                    continue
                a = 1 + TYPES.index(leg)
                b = 1 + TYPES.index(out)
                net = max(0, opening[c][a] - floor)
                qty = max(
                    0, min(cap, notices[ref][1], net * num // den, net - drawn[c, a])
                )
                drawn[c, a] += qty
                due[c][a] -= qty
                due[d][b] += qty
        destinations = {}
        direct = defaultdict(lambda: [0, 0])
        for c, leg, ref, issue, issuer_day, payee_day, floor, den in mandates(day):
            addrs = {}
            for role, cut in (("款源", issuer_day), ("直付", payee_day), ("保全", day)):
                _, addrs[role] = max(
                    (eff, addr)
                    for child, lcase, typ, mid, what, opened, eff, addr in bank
                    if mid == ref and what == role and opened <= day and eff <= cut
                )
            idx = 1 + TYPES.index(leg)
            gross = due[c][idx]
            hold = (max(0, gross - floor) + den - 1) // den
            destinations[c, leg] = (
                addrs["款源"],
                addrs["直付"],
                gross - hold,
                addrs["保全"],
                hold,
            )
            direct[due[c][0]][idx - 1] += gross - hold
        for i, k in enumerate(world.IDS):
            a, b = direct[k]
            papers.append(r.endorsement(day, i, a, b))
        result[day] = due
        routed[day] = destinations
    return papers, result, routed
