"""Offline exhaustive reference. Fixed advance decisions separate the mutually exclusive windows."""

from itertools import chain


def enumerate_seats(jobs, sheet, initial, absent, fixed, blocked):
    ordered = sorted(jobs, key=lambda j: j["id"])
    policy = sheet["staff"]
    occupied = {}
    spend = {k: 0 for k in sheet["pools"]}
    assigned = {}
    for job, staff in initial:
        assigned[job["id"]] = staff
        if staff is not None:
            occupied.setdefault(staff, []).append((job["start"], job["end"]))
            spend[policy[staff]["pool"]] += job["units"] * policy[staff]["unit"]

    def extend(i):
        if i == len(ordered):
            if all(
                not j.get("after")
                or assigned[j["id"]] is None
                or assigned.get(j["after"]) is not None
                for j in ordered
            ):
                yield (
                    tuple((j, assigned[j["id"]]) for j in ordered),
                    sum(spend.values()),
                )
            return
        job = ordered[i]
        key = job["id"]
        for worker in (
            [fixed[key]] if key in fixed else [*sorted(job["eligible"]), None]
        ):
            if worker is None:
                assigned[key] = None
                yield from extend(i + 1)
            else:
                if (
                    worker not in job["eligible"]
                    or worker in absent
                    or blocked.get(key) == worker
                ):
                    continue
                seen = occupied.setdefault(worker, [])
                if any(
                    job["start"] < end and start < job["end"] for start, end in seen
                ):
                    continue
                pool = policy[worker]["pool"]
                usage = job["units"] * policy[worker]["unit"]
                if spend[pool] + usage > sheet["pools"][pool]:
                    continue
                seen.append((job["start"], job["end"]))
                spend[pool] += usage
                assigned[key] = worker
                yield from extend(i + 1)
                spend[pool] -= usage
                seen.pop()

    yield from extend(0)


def lost(rows):
    return (
        sum(c is None and j["rank"] == "urgent" for j, c in rows),
        sum(c is None for j, c in rows),
    )


def names(rows):
    return tuple((c is None, c or "") for _, c in rows)


def pairs(rows):
    return {job["id"]: staff for job, staff in rows}


def choices(tag, book, sheet, fixed, banned):
    for k, locks in fixed.items():
        rows = book["advance"] if k == "" else book["after"].get(k, [])
        if not set(locks).issubset({j["id"] for j in rows}):
            return None
    for advance, _ in enumerate_seats(
        book["advance"], sheet, (), (), fixed.get("", {}), {}
    ):
        leaves = {}
        losses = []
        bill = 0
        serial = names(advance)
        for k, rows in sorted(book["after"].items()):
            leaf = None
            for later, paid in enumerate_seats(
                rows,
                sheet,
                advance,
                sheet["relief"][k],
                fixed.get(k, {}),
                banned.get(k, {}),
            ):
                loss = lost(advance + later)
                key = (loss, paid, names(later))
                if leaf is None or key < leaf[0]:
                    leaf = (key, later)
            if leaf is None:
                break
            (loss, paid, tail), later = leaf
            losses.append(loss)
            bill += paid
            serial += tail
            leaves[k] = pairs(later)
        else:
            yield (
                tuple(losses),
                bill,
                dict(id=tag, advance=pairs(advance), after=leaves),
            )


def plan_order(p):
    return tuple(
        (c is None, c or "")
        for m in [p["advance"], *(x[1] for x in sorted(p["after"].items()))]
        for _, c in sorted(m.items())
    )


def optimal(tag, book, sheet, fixed, banned):
    windows = sorted(book["after"])
    batches = {"": book["advance"], **book["after"]}
    for w, locks in fixed.items():
        if not set(locks).issubset({j["id"] for j in batches.get(w, [])}):
            return None
    ids = sorted({j.get("desk", 0) for jobs in batches.values() for j in jobs})
    blanks = tuple((0, 0) for _ in windows)
    plans = {blanks: (0, dict(id=tag, advance={}, after={w: {} for w in windows}))}

    def trim(dom):
        # Adding future nonnegative losses preserves componentwise lexicographic dominance.
        return {
            k: v
            for k, v in dom.items()
            if not any(j != k and all(a <= b for a, b in zip(j, k)) for j in dom)
        }

    def choose(table, key, paid, plan):
        v = table.get(key)
        if v is None or (paid, plan_order(plan)) < (v[0], plan_order(v[1])):
            table[key] = (paid, plan)

    for site in ids:
        part = {
            w: [j for j in rows if j.get("desk", 0) == site]
            for w, rows in batches.items()
        }
        lock = {
            w: {
                k: v
                for k, v in fixed.get(w, {}).items()
                if k in {j["id"] for j in rows}
            }
            for w, rows in part.items()
        }
        local = {}
        for loss, paid, plan in choices(
            tag,
            dict(advance=part[""], after={w: part[w] for w in windows}),
            sheet,
            lock,
            banned,
        ):
            choose(local, loss, paid, plan)
        joint = {}
        for loss, (paid, plan) in trim(local).items():
            for prev, (cost, left) in plans.items():
                key = tuple((a + c, b + d) for (a, b), (c, d) in zip(loss, prev))
                merged = dict(
                    id=tag,
                    advance=left["advance"] | plan["advance"],
                    after={w: left["after"][w] | plan["after"][w] for w in windows},
                )
                choose(joint, key, paid + cost, merged)
        plans = trim(joint)
    if not plans:
        return None
    return min(
        plans.items(),
        key=lambda kv: (sorted(kv[0], reverse=True), kv[1][0], plan_order(kv[1][1])),
    )[1][1]


class Registry:
    def __init__(self):
        self.terms = {}
        self.books = {}
        self.plans = {}
        self.log = {}

    def run(self, op):
        kind = op["kind"]
        if kind in ("terms", "book"):
            table = self.books if kind == "book" else self.terms
            name = op["id"]
            if table.setdefault(name, op) != op:
                raise ValueError(name)
            return name
        if kind == "get":
            return self.plans.get(op["id"], (None,))[0]
        if kind in ("amend", "receipt"):
            key = (op["ticket"], op["rev"])
            if kind == "receipt":
                return self.log.get(key, (None, None))[1]
            if key in self.log:
                prev, ans = self.log[key]
                if prev != op:
                    raise ValueError(key)
                return ans

        def seal(id, b, t, fixed, blocked):
            result = optimal(id, self.books[b], self.terms[t]["sheet"], fixed, blocked)
            if result is not None:
                if self.plans.setdefault(id, (result, b, t)) != (result, b, t):
                    raise ValueError(id)
            return result

        if kind == "quote":
            return seal(op["id"], op["book"], op["terms"], {}, {})
        old, b, t = self.plans[op["base"]]
        w = op["window"]
        if kind == "renew":
            nxt = self.books[op["book"]]
            ids = {j["id"] for j in nxt["advance"]}
            if any(k not in old["after"].get(w, {}) for k in op["accepted"]):
                return None
            fixed = {
                "": {k: v for k, v in old["advance"].items() if k in ids},
                w: {k: old["after"][w][k] for k in op["accepted"]},
            }
            return seal(op["id"], op["book"], op["terms"], fixed, {})
        picks = op["seats"]
        bad = [
            i
            for i, k in enumerate(picks)
            if k not in old["after"].get(w, {}) or picks.count(k) > 1
        ]
        if not bad:
            fixed = {
                "": old["advance"],
                **{
                    k: {j: v for j, v in a.items() if k != w or j not in picks}
                    for k, a in old["after"].items()
                },
            }
            blocked = {w: {j: old["after"][w][j] for j in picks}}
            if seal(op["successor"], b, t, fixed, blocked) is None:
                bad = list(range(len(picks)))
        ans = dict(
            ticket=op["ticket"],
            rev=op["rev"],
            decision="rejected" if bad else "accepted",
            invalid=bad,
        )
        self.log[key] = (op, ans)
        return ans
