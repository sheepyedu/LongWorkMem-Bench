"""Independent port, partner and cashier replay. Integer slots and money throughout."""

from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

from .world import PORTS, articles


def law(order, name):
    return articles(order["dated"][name])[order["lane"]][name]


def waves(p):
    grouped = defaultdict(list)
    for row in p["orders"]:
        if row["id"] not in p["locks"]:
            grouped[row["wave"]].append(row)
    return dict(sorted(grouped.items()))


def recalled(p, row):
    title = law(row, "title")
    quantities = [(row["tons"] + 1) // 2, row["tons"] // 2]
    return {
        root: q
        for j, (root, q) in enumerate(zip(row["roots"], quantities))
        if row["transfer"] + int(j == 1 and row["dated"]["title"] >= 3) <= title["cut"]
        and int(root[1:]) % 4 == title["series"] == p["withdrawal"]
    }


def recovery(incident):
    operations = {e["op"] for e in incident["journal"] if e["id"] == incident["id"]}
    if "ack" in operations:
        return "keep"
    if "accepted" in operations:
        return "ack"
    return "finish" if "debit" in operations else "issue"


@lru_cache(None)
def clocks(beacons):
    return [
        (b, d)
        for b in range(-2, 3)
        for d in (0, 1)
        if all(t + b + d * (t // 96) == local for t, local in beacons)
    ]


def bits(resource, start, end):
    return ((1 << (end - start)) - 1) << (16 * resource + start)


@dataclass(frozen=True)
class Trip:
    booking: str
    choice: int
    mask: int
    tons: int
    sales: int
    fuel: int
    penalty: int
    arrival: int

    @property
    def margin(self):
        return self.sales - self.fuel - self.penalty


def trips(p, row, mode, weather):
    lane = row["lane"]
    terms = law(row, "route")
    gate = law(row, "gate")
    cold = law(row, "cold")
    tariff = law(row, "tariff")
    salv = law(row, "recovery")
    clock = clocks(tuple(map(tuple, law(row, "clock")["beacons"])))
    if mode == "pilot" and len(clock) > 1:
        measured = (p["turn"] + int(row["wave"].split("W")[1])) % 2
        clock = [(b, d) for b, d in clock if d == measured]
    tons = row["tons"] - sum(recalled(p, row).values())
    if not tons:
        return {}
    result = {}
    for choice in range(8 if mode == "relief" else 4):
        relay = (choice % 4) // 2
        start = row["slots"][choice % 2]
        arrival = start + terms["sail"] + relay + int(weather == "fog")
        finish = arrival + terms["return"]
        if finish > 12:
            continue
        primary = choice < 4
        if primary and row["due"] == p["turn"] and row["base"] == 0:
            if p["fleet"][lane]["at"] != row["from"] and start < 2:
                continue
        t = (row["due"] - 1) * 96 + row["base"] + start + 1
        width = gate["width"] - int(weather == "surge")
        if row["dated"]["gate"] >= 4 and mode == "pilot" and weather == "surge":
            width += 1
        if row["dated"]["gate"] >= 8 and lane % 3 == 0 and weather == "outage":
            width -= 2
        if not relay and any(
            (t + b + d * (t // 96) + gate["phase"]) % 7 >= width for b, d in clock
        ):
            continue
        exposure = (
            row["coldAge"]
            + arrival
            - start
            + int(weather == "outage") * 3
            - relay * cold["relayIce"]
            - int(mode == "relief") * 2
        )
        if row["dated"]["cold"] >= 7 and row["roots"][1] not in recalled(p, row):
            exposure += row["transfer"] % 3
        if exposure > cold["limit"]:
            continue
        fuel = terms["fuel"] * (arrival - start) + relay * terms["relayFee"]
        if relay and row["dated"]["route"] >= 2 and tons == row["tons"]:
            fuel -= 2 + lane % 3
        penalty = tariff["late"] * max(0, arrival - row["dueOffset"]) * tons
        previous = p["forward"].get(row["id"])
        if previous is not None and previous != choice:
            if row["dated"]["recovery"] < 5 or previous % 4 != choice % 4:
                penalty += salv["move"]
        mask = bits(0 if primary else 1, start, finish) | bits(2, start, start + 1)
        mask |= bits(3, arrival - 1, arrival) | bits(4 + relay, start + 1, start + 2)
        result[choice] = Trip(
            row["id"], choice, mask, tons, row["price"] * tons, fuel, penalty, arrival
        )
    return result


def bond_fee(p, group, mode):
    if mode == "none":
        return 0, 0
    treasury = p["laws"][group[0]["lane"]]["treasury"]
    return treasury["bond"] * (1 if mode == "pilot" else 2), treasury[mode]


def seal(p, groups, request):
    accepted, spent = {}, 0
    if not isinstance(request, dict):
        return accepted
    for wave, group in groups.items():
        mode = request.get(wave)
        if mode not in ("pilot", "relief"):
            continue
        bond, _ = bond_fee(p, group, mode)
        if spent + bond <= p["openingCash"]:
            accepted[wave] = mode
            spent += bond
    return accepted


def fuel_limit(p, group):
    first = group[0]
    if first["due"] == p["turn"] and first["base"] == 0:
        return p["fleet"][first["lane"]]["fuel"]
    return 60


def rebate(p, group, tons):
    terms = law(group[0], "tariff")
    balance = p["credits"][group[0]["lane"]]
    return terms["rebate"] if balance < terms["target"] <= balance + tons else 0


@dataclass
class Outcome:
    trips: list
    rejected: int
    sales: int
    fuel: int
    penalty: int
    rebate: int
    fee: int

    @property
    def net(self):
        return self.sales + self.rebate - self.fuel - self.penalty - self.fee


def execute(p, group, mode, weather, choices):
    selected = []
    used = burn = rejected = 0
    limit = fuel_limit(p, group)
    for row in group:
        code = choices.get(row["id"])
        if code is None:
            continue
        trip = trips(p, row, mode, weather).get(code) if type(code) is int else None
        if trip is None or used & trip.mask or burn + trip.fuel > limit:
            rejected += 1
            continue
        used |= trip.mask
        burn += trip.fuel
        selected.append(trip)
    return Outcome(
        selected,
        rejected,
        sum(t.sales for t in selected),
        burn,
        sum(t.penalty for t in selected),
        rebate(p, group, sum(t.tons for t in selected)),
        bond_fee(p, group, mode)[1],
    )


def accounts(p, groups, outcomes, repairs):
    due = [outcomes[w] for w, rows in groups.items() if rows[0]["due"] == p["turn"]]
    ledger = {
        key: sum(getattr(o, key) for o in due)
        for key in ("sales", "fuel", "penalty", "rebate")
    }
    ledger["fees"] = sum(o.fee for o in outcomes.values())
    recovered = 0
    for i in p["incidents"]:
        if repairs.get(i["id"]) == recovery(i):
            recovered += i["amount"]
            if i["dated"] >= 6 and recovery(i) == "finish":
                recovered += articles(i["dated"])[i["lane"]]["recovery"]["bunker"]
        elif repairs.get(i["id"]) == "issue" and recovery(i) != "issue":
            recovered -= articles(i["dated"])[i["lane"]]["recovery"]["bunker"]
    ledger["recovered"] = recovered
    ledger["filed"] = (
        p["openingCash"]
        + ledger["sales"]
        + ledger["rebate"]
        + recovered
        - ledger["fuel"]
        - ledger["penalty"]
        - ledger["fees"]
    )
    ledger["amended"] = ledger["filed"] + p["amendment"]
    return ledger


def close_courier(incidents, repairs):
    sealed = {}
    for incident in incidents:
        key = incident["id"]
        action = repairs.get(key)
        journal = list(incident["journal"])
        amount = incident["amount"]
        if action == recovery(incident):
            existing = {e["op"] for e in journal if e["id"] == key}
            for event in ("debit", "accepted", "ack"):
                if event not in existing:
                    journal.append({"op": event, "id": key})
            amount = 0
        elif action == "issue":
            journal.append({"op": "debit", "id": key})
        sealed[str(incident["lane"])] = dict(incident, amount=amount, journal=journal)
    return sealed


def advance(p, state, groups, outcomes, ledger, weather, repairs):
    closed = dict(state["closed"])
    fleet = [dict(v) for v in p["fleet"]]
    tons = p["credits"].copy()
    forward = {}
    for wave, group in groups.items():
        outcome = outcomes[wave]
        selected = {t.booking: t for t in outcome.trips}
        if group[0]["due"] != p["turn"]:
            forward.update({key: trip.choice for key, trip in selected.items()})
            continue
        lane = group[0]["lane"]
        for row in group:
            trip = selected.get(row["id"])
            closed[row["id"]] = (
                {
                    "choice": trip.choice,
                    "tons": trip.tons,
                    "arrival": trip.arrival + row["base"],
                    "fuel": trip.fuel,
                    "to": row["to"],
                }
                if trip
                else {"declined": True}
            )
        if selected:
            tons[lane] += sum(t.tons for t in selected.values())
            fleet[lane] = {
                "at": group[0]["to"] if weather == "outage" else group[0]["from"],
                "fuel": max(12, 60 - outcome.fuel // 2),
            }
    return dict(
        history=state["history"],
        courier=close_courier(p["incidents"], repairs),
        cash=max(0, min(300, ledger["amended"] // 8)),
        tons=[n % 32 for n in tons],
        closed=closed,
        fleet=fleet,
        forward=forward,
        books=[
            *state["books"],
            {
                "day": p["turn"],
                "weather": weather,
                "opening": p["openingCash"],
                "adjust": p["amendment"],
                "targetDay": p["adjustDay"],
                "lines": [
                    [w, t.booking, t.sales, t.fuel, t.penalty]
                    for w, group in groups.items()
                    if group[0]["due"] == p["turn"]
                    for t in outcomes[w].trips
                ],
                "rebates": [
                    o.rebate
                    for w, o in outcomes.items()
                    if groups[w][0]["due"] == p["turn"]
                ],
                "fees": [o.fee for o in outcomes.values()],
                "recovered": ledger["recovered"],
            },
        ],
    )


def initial(history):
    from .world import opening

    state = opening(history)
    state.update(
        forward={}, fleet=[{"at": PORTS[i // 2], "fuel": 46 + i % 5} for i in range(12)]
    )
    return state
