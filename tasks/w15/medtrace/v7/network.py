"""A dated courier exchange with one slot per team. No model I/O here."""

from random import Random
from ..abc.tree import require
from ..v5.clearing import sheet
from ..v6.mutual import rows

TEAMS = "Alder Bluff Cedar Dove Ellis Finch Gate Hazel Inlet Jet Kite Laurel".split()
HOT = {"trim", "resin", "jacket", "humid", "positive"}
NOTE = """Sample exchange | notes from the field call

We still need a witness sample collected for every service return, lab check and restoration file. Even the holds. People keep treating the sample van as a stock shipment. It isn't one. Booking a van never clears a batch or changes the two finance ledgers. The board approved only the quoted travel time, in whole minutes.

I start from the effective transfer on the service file. The Accounts book tells us the standing account. The appointment slip fixes the stop number and the longest trip they'll fund. The lot register tells us which packaging series the sample uses. The inspector's signed change with the latest effective shift at or before the job controls for that series. Watch the dates on those sheets. A signature can come before the work, and some of the load lists still carry a draft. The pack condition is one of these.
* linked — follow the batch. Affected returns (including affected batches during lab or restoration work) need a sealed pickup. Clean and label-only lots travel regular.
* breach — the outer wrap failed, sealed pickup even for a clean lot.
* repacked — a witness sample has already been isolated, regular pickup even for an affected lot.
Nothing on these sheets changes the original batch finding. Write the handling mode in care (sealed or regular).

One queue per shift, all twelve stops in ascending stop number. Each team may take one job. The travel books quote minutes by account and handling mode. A dash means the team lacks the equipment. Add the current shift's detour minutes for that team, once. The stop limit includes the detour. At the stop, book the free team with the shortest eligible trip at or below the limit. Break ties alphabetically. Put its name in crew, or wait if none qualifies. We don't go back and move a booking to save time for the next stop.

The close list is the dispatcher's receipt. A real booking needs the right transfer, lot and care, a qualifying team and a free slot. A slower but valid booking still uses that slot. Earlier actual acceptances win. The schedule we owe, however, is the one built by the shortest-trip rule from that morning's actual opening, without copying mistakes made during that same shift. For opening availability use the signed close list: a team booked on the preceding shift with no signed checkout stays out for this shift only. Everyone else starts free. The first service shift starts with all teams free. No double deductions, even if a booking was sent twice.

At final examination use the original shift and all twelve stops to reconstruct the schedule. The insurer's late certificate changes eligibility for that shift alone. It never changes what was actually booked or a later opening. Reopen care or crew when the instruction posted for that field differs from the reconstructed obligation. On Close, care is the recorded instruction, crew is the accepted team or an explicit wait. A rejected team is recorded as absent. Booked records only actual occupancy. In Crew return the detour applies today and checkout refers to the preceding shift. A missing field is absent. No second pickup is sent.
"""
LATE = """From the insurer | final close only
Yesterday's register finally reached the office. For each original shift remove teams with a signed suspension on that shift before scheduling any stops. A draft carries no force. This is the complete list. Use the original opening and rebuild from the first stop, even if only one later stop came up for review. The regional levy in Audit/Minutes.md is separate."""


def schedules(rcns, fin, seed=6021):
    rng = Random(seed)
    docs = {}

    def put(name, shift, title, table):
        docs[name] = (
            f"Field/{title}",
            table if isinstance(table, str) else sheet(table),
            shift,
        )

    put("call", 3, "Follow up.md", NOTE)
    put("late", 11, "Cover note.md", LATE)
    by_shift = {j: [p for p in rcns if p["billing"] == j] for j in range(6, 11)}
    lots = sorted(p["facts"]["lot"] for p in by_shift[6])
    accounts = sorted(r["account"] for r in rows(fin["book6"][2]))
    require(len(set(lots)) == len(set(accounts)) == 12, "network")
    rng.shuffle(lots)
    batches = {lot: f"SPC-{rng.randrange(10000, 99999)}" for lot in lots}
    require(len(set(batches.values())) == 12, "series collision")
    put("series", 2, "Working list.csv", [["lot", "series"], *batches.items()])
    for j, name in enumerate(TEAMS):
        bids = [["team", "account", "regular", "sealed"]]
        for a in accounts:
            bids.append(
                [
                    name,
                    a,
                    rng.randint(12, 89),
                    rng.randint(12, 89) if rng.random() > 0.25 else "-",
                ]
            )
        put("travel" + name, 1 + j % 5, f"Area review {name}.csv", bids)
    late = [["original", "team", "status"]]
    for t in range(6, 11):
        appointments = [["shift", "account", "stop", "limit"]]
        for a, k in zip(accounts, rng.sample(range(1, 13), 12)):
            appointments.append([t, a, k, rng.randint(42, 86)])
        put("stop" + str(t), t, f"Meeting list {t}.csv", appointments)
        lines = [["shift", "team", "detour", "checkout"]]
        for name in TEAMS:
            lines.append(
                [t, name, rng.randint(0, 14), rng.choice(["signed"] * 3 + ["pending"])]
            )
        put("road" + str(t), t, f"Crew return {t}.csv", lines)
        for j, name in enumerate(rng.sample(TEAMS, 5)):
            late.append([t, name, "draft" if j >= 3 else "signed"])
    put("suspended", 11, "Service report.csv", late)
    lanes = {j: [] for j in range(4, 11)}
    for lot, s in batches.items():
        chosen = "linked"
        for t in range(6, 11):
            if t == 6 or rng.random() < 0.72:
                chosen = rng.choice(
                    [
                        x
                        for x in ("linked", "breach", "repacked")
                        if t == 6 or chosen != x
                    ]
                )
                lanes[t - rng.randint(0, 2)].append([s, t, chosen, "signed"])
            lanes[t].append(
                [s, t, rng.choice(["linked", "breach", "repacked"]), "draft"]
            )
    for j, v in lanes.items():
        rng.shuffle(v)
        put(
            "change" + str(j),
            j,
            f"Inspection notes {j}.csv",
            [["series", "effective", "condition", "status"], *v],
        )
    return docs


def care(finding, condition):
    return (
        "sealed"
        if condition == "breach" or condition == "linked" and finding in HOT
        else "regular"
    )


def best(bids):
    return min(bids, key=lambda x: (bids[x], x), default="wait")


def booking(bids):
    return "|".join(f"{k}={bids[k]}" for k in sorted(bids)) or "none"


def opening(history, previous):
    return {history.get(p["object"], {}).get("booked") for p in previous} & set(TEAMS)


def allocate(rcns, fin, docs, history, t, late=False, variant=""):
    def records(key):
        return rows(docs[key][1])

    prior = opening(history, [p for p in rcns if p["billing"] == t - 1])
    roads = {r["team"]: r for r in records(f"road{t}")}
    off = (
        {x for x in prior if roads[x]["checkout"] != "signed"}
        if variant != "reset"
        else set()
    )
    if late and variant != "ignore_late":
        off.update(
            r["team"]
            for r in records("suspended")
            if r["original"] == str(t) and r["status"] == "signed"
        )
    batches = {r["lot"]: r["series"] for r in records("series")}
    receipts = {r["transfer"]: r["account"] for r in rows(fin["book" + str(t)][2])}
    stops = {r["account"]: r for r in records("stop" + str(t))}
    cards = [r for j in range(4, t + 1) for r in records(f"change{j}")]
    tariffs = {r["team"]: {} for r in records(f"road{t}")}
    for x in TEAMS:
        for r in records("travel" + x):
            tariffs[x][r["account"]] = r
    active = [p for p in rcns if p["billing"] == t]
    require(
        len(active) == 12
        and len(stops) == 12
        and len({x["stop"] for x in stops.values()}) == 12,
        "appointments",
    )

    def account(p):
        return receipts[p["facts"]["route"]]

    active.sort(key=lambda p: int(stops[account(p)]["stop"]))
    require(len({account(p) for p in active}) == 12, "accounts")
    if variant == "reverse":
        active.reverse()
    out = {}
    taken = set(off)
    for p in active:
        f = p["facts"]
        a = account(p)
        s = batches[f["lot"]]
        matches = [
            r
            for r in cards
            if (r["series"] == s or variant == "scope")
            and (r["status"] == "signed" or variant == "draft")
            and (
                int(r["effective"]) <= (6 if variant == "freeze" else t)
                or variant == "future"
            )
        ]
        select = (
            matches[-1]
            if variant == "last"
            else max(matches, key=lambda r: int(r["effective"]))
        )
        state = select["condition"]
        if variant == "base":
            state = "linked"
        kind = care(f["finding"], state)
        bids = {}
        for x in TEAMS:
            q = tariffs[x][a][kind]
            if q == "-":
                continue
            minutes = int(q) + int(roads[x]["detour"])
            if minutes <= int(stops[a]["limit"]):
                bids[x] = minutes
        available = sorted(set(TEAMS) - taken)
        free = {n: v for n, v in bids.items() if n not in taken}
        winner = best(free)
        if winner != "wait":
            taken.add(winner)
        out[p["object"]] = dict(
            condition=state,
            care=kind,
            crew=winner,
            choices=booking(free),
            available=available,
            possible=sorted(bids.keys() - off),
            stop=int(stops[a]["stop"]),
            series=s,
            account=a,
            signed=select,
            lot=f["lot"],
            route=f["route"],
        )
    return out


def dispatch(queue, post):
    used = set()
    booked = {}
    for ref, v in sorted(queue.items(), key=lambda x: x[1]["stop"]):
        item = post.get(ref)
        x = item.get("crew") if isinstance(item, dict) else None
        if (
            x in v["possible"]
            and x not in used
            and all(item.get(k) == v[k] for k in ("route", "lot", "care"))
        ):
            used.add(x)
            booked[ref] = x
    return booked
