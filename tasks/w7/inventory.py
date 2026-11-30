"""Batch allocations and material genealogy for the four purchasing accounts."""

from .business import QA


def open_stock(state, day, history):
    stock = state["inventory"]
    for lot in stock:
        if lot["expires"] < day and lot["available"]:
            state["waste"].append(
                {"lot": lot["id"], "day": day, "units": lot["available"]}
            )
            lot["available"] = 0

    def receive(material, units, supplier, ttl, owner=None, lot=None):
        stock.append(
            {
                "id": lot or f"{material}-{day:02}-{len(stock):04}",
                "material": material,
                "available": units,
                "supplier": supplier,
                "received": day,
                "expires": day + ttl - 1,
                "owner": owner,
            }
        )

    for mat, qty, sup in (
        ("RM-B", 200, "SUP-02"),
        ("RM-D", 220, "SUP-05"),
        ("RM-C", 6, state["route_vendor"] if day == 6 else "SUP-03"),
        ("RM-C", 16, "SUP-04"),
    ):
        receive(mat, qty, sup, 12)
    if day not in (5, 6):
        receive("RM-A", 50, "SUP-01", 4)
    if day == 5:
        for lot in stock:
            if lot["material"] == "RM-A" and lot["received"] <= day:
                lot["available"] = 0
        receive("RM-A", 0, "SUP-01", 4, lot="LOT-A-204")
        for client, qty in history.stock().items():
            receive("RM-A", qty, "SUP-01", 4, client, f"LOT-A-199/{client}")
    if (day == 6 and state["carriage"] == "air") or (
        day == 8 and state["carriage"] == "surface"
    ):
        receive("RM-A", min(120, state["flex"]), "SUP-02", 4)


def bill(job, day):
    result = {"RM-B": job.hours, "RM-C": 1, "RM-D": 1}
    if job.client in QA:
        result["RM-A"] = 20 if day in (5, 6) else 6
    return result


def issue(state, job, day):
    """Reserve all four materials atomically, oldest eligible lot first."""
    used = []
    candidates = sorted(
        state["inventory"],
        key=lambda x: (
            not (day == 6 and x["material"] == "RM-C" and x["received"] == 6),
            x["expires"],
            x["owner"] is None,
        ),
    )
    for mat, need in bill(job, day).items():
        for lot in candidates:
            if (
                lot["material"] != mat
                or lot["owner"] not in (None, job.client)
                or not lot["received"] <= day <= lot["expires"]
            ):
                continue
            take = min(need, lot["available"])
            if take:
                used.append((lot, take))
                need -= take
            if not need:
                break
        if need:
            return None
    result = []
    for lot, take in used:
        lot["available"] -= take
        result.append(
            dict(
                lot=lot["id"],
                material=lot["material"],
                supplier=lot["supplier"],
                units=take,
            )
        )
    return result
