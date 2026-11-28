"""Independent full-product reference for the bounded operating instances."""

from pathlib import Path


def alternatives(tag, book, sheet, fixed, banned):
    from itertools import product

    def assignments(jobs, known, excluded):
        return product(
            *(
                [known[j["id"]]]
                if j["id"] in known
                else [c for c in sorted(j["eligible"]) if c != excluded.get(j["id"])]
                + [None]
                for j in jobs
            )
        )

    def cost(rows, absent, boundary):
        sums = {p: 0 for p in sheet["pools"]}
        assigned = {j["id"]: c for j, c in rows}
        for n, (j, c) in enumerate(rows):
            if c is None:
                continue
            if c not in j["eligible"] or (n >= boundary and c in absent):
                return None
            if j.get("after") and assigned.get(j["after"]) is None:
                return None
            person = sheet["staff"][c]
            sums[person["pool"]] += person["unit"] * j["units"]
            if sums[person["pool"]] > sheet["pools"][person["pool"]]:
                return None
            if any(
                c == other and max(j["start"], k["start"]) < min(j["end"], k["end"])
                for k, other in rows[:n]
            ):
                return None
        return sum(sums.values())

    def serial(xs):
        return tuple((c is None, c or "") for c in xs)

    early = sorted(book["advance"], key=lambda j: j["id"])
    best = None
    for e in assignments(early, fixed.get("", {}), {}):
        r = tuple(zip(early, e))
        if cost(r, (), len(r)) is None:
            continue
        deficits = []
        bill = 0
        ordering = serial(e)
        windows = {}
        for w, items in sorted(book["after"].items()):
            jobs = sorted(items, key=lambda j: j["id"])
            if set(fixed.get(w, {})) - {j["id"] for j in jobs}:
                break
            winner = None
            for later in assignments(jobs, fixed.get(w, {}), banned.get(w, {})):
                full = r + tuple(zip(jobs, later))
                expense = cost(full, sheet["relief"][w], len(r))
                if expense is None:
                    continue
                lack = (
                    sum(c is None and j["rank"] == "urgent" for j, c in full),
                    sum(c is None for _, c in full),
                )
                score = (lack, expense, serial(later))
                if winner is None or score < winner[0]:
                    winner = (score, later)
            if winner is None:
                break
            (lack, expense, vector), later = winner
            deficits.append(lack)
            bill += expense
            ordering += vector
            windows[w] = dict(zip([j["id"] for j in jobs], later))
        else:
            yield (
                tuple(deficits),
                bill,
                dict(
                    id=tag,
                    advance=dict(zip([j["id"] for j in early], e)),
                    after=windows,
                ),
            )


def seating(tag, book, sheet, fixed, banned):
    from itertools import product

    def key(plan):
        return [
            (v is None, v or "")
            for d in [plan["advance"]] + [p for _, p in sorted(plan["after"].items())]
            for _, v in sorted(d.items())
        ]

    batches = {"": book["advance"], **book["after"]}
    if any(
        set(locks) - {j["id"] for j in batches.get(w, [])} for w, locks in fixed.items()
    ):
        return None
    sites = {j.get("desk", 0) for jobs in batches.values() for j in jobs}
    fronts = []
    for site in sorted(sites):
        b = {
            w: [j for j in jobs if j.get("desk", 0) == site]
            for w, jobs in batches.items()
        }
        f = {
            w: {j["id"]: fixed[w][j["id"]] for j in rows if j["id"] in fixed.get(w, {})}
            for w, rows in b.items()
        }
        advance = b.pop("")
        unique = {}
        for loss, bill, plan in alternatives(
            tag, dict(advance=advance, after=b), sheet, f, banned
        ):
            if loss not in unique or (bill, key(plan)) < (
                unique[loss][0],
                key(unique[loss][1]),
            ):
                unique[loss] = (bill, plan)
        fronts.append(
            [
                (x, *v)
                for x, v in unique.items()
                if not any(x != y and all(j <= i for i, j in zip(x, y)) for y in unique)
            ]
        )
    best = None
    for options in product(*fronts):
        losses = [
            (sum(a for a, _ in vals), sum(b for _, b in vals))
            for vals in zip(*(o[0] for o in options))
        ]
        plan = dict(id=tag, advance={}, after={w: {} for w in book["after"]})
        for _, _, p in options:
            plan["advance"].update(p["advance"])
            for w, vals in p["after"].items():
                plan["after"][w].update(vals)
        rank = (sorted(losses, reverse=True), sum(o[1] for o in options), key(plan))
        if best is None or rank < best[0]:
            best = (rank, plan)
    return best[1] if best else None


def repair(work):
    from inspect import getsource
    from tasks.c2.lineage.reference import repair as base
    from . import desk

    lib = work / "project/branchlib"
    # The reference changes several of the same shipped modules. Reattach the duty adapters once.
    base(work)
    for p in (Path(desk.__file__).parent / "legacy").glob("*.inc"):
        f = lib / (p.stem + ".py")
        s = f.read_text()
        if p.read_text().split("(", 1)[0] not in s:
            f.write_text(s + "\n" + p.read_text())
    p = lib / "project.py"
    p.write_text(
        p.read_text().split("\ndef seating(", 1)[0]
        + "\n"
        + getsource(alternatives)
        + "\n"
        + getsource(seating)
    )
    p = lib / "verdict.py"
    s = p.read_text().replace("if a not in picks", "if w != win or a not in picks")
    s = s.replace(
        'fixed[win]={key:plan["after"][win][key] for key in op["accepted"]}',
        """found=store.get("staff-book",op["book"])
        present={j["id"] for j in found["advance"]}
        fixed[""]={k:v for k,v in fixed[""].items() if k in present}
        if any(key not in plan["after"].get(win,{}) for key in op["accepted"]):return None
        fixed[win]={key:plan["after"][win][key] for key in op["accepted"]}""",
    )
    p.write_text(s)
