"""Independent identifying registers for shipment trace, claims and standing production calls."""

import hashlib

from .business import CLIENTS, NAMES


def key(system, ref):
    raw = (
        hashlib.blake2b(f"{system}:{ref}:17217".encode(), digest_size=5)
        .hexdigest()
        .upper()
    )
    return f"{system}-{raw}"


def issue_orders(box, week, jobs, table, put):
    project = []
    for job in jobs:
        customer = NAMES[CLIENTS.index(job.client)]
        po = key("PO", job.id)
        route = key("RT", job.id)
        terms = key("REV", po)
        project.append((job.id, po, route))
        put(
            box / "Order correspondence",
            po + ".eml",
            f"From: orders@{customer.lower()}.example\nSubject: {po} | week {week} release\n\n"
            f"Our authorized call for {customer} ({job.client}) falls in delivery week {week}. "
            f"The commitment follows ledger advice {terms}. Use the released manufacturing instruction {route}.",
        )
        put(
            box / "Control schedules",
            route + ".md",
            f"Plant A | operating window {week}\n\nRouting instruction {route} is effective on release of {po}. "
            f"The work center order consumes {job.hours} hours of {job.family} processing before any required changeover. "
            f"Sequence and resources are the responsibility of the controller signing the weekly booking.",
        )
        put(
            box / "Sales schedules",
            terms + ".md",
            f"Commercial accounting record {terms}\n\nThe contract controller attributes USD {job.margin:,} "
            f"of contribution to accepted delivery of {po}. The reserved but unfilled order instead incurs "
            f"USD {job.delay:,} of delay charges. These amounts enter earnings at the release cut. "
            "They carry no same-day bank value.",
        )
    table(
        box / f"week-{week:02} release.csv",
        ["work order", "customer PO", "routing authority"],
        project,
    )


def shipped(lot):
    return lot["day"] < 9 or CLIENTS.index(lot["client"]) % 2 == 0


def genealogy(box, state, table):
    lots = [l for l in state["lots"] if "lot" in l]
    shipment = []
    consumption = []
    receipts = {}
    for lot in lots:
        batch = key("ERP", lot["lot"])
        ship = key("DO", batch)
        shipment.append(
            (
                ship,
                batch,
                lot["lot"],
                lot["client"],
                "delivered" if shipped(lot) else "in process",
            )
        )
        for item in lot["issues"]:
            receipt = key("GR", item["lot"])
            consumption.append((batch, receipt, item["material"], item["units"]))
            receipts[receipt] = (receipt, key("VN", item["lot"]), item["supplier"])
    table(
        box / "warehouse transfers.csv",
        ["delivery", "ERP batch", "production ID", "customer", "status"],
        shipment,
    )
    table(
        box / "actual material issues.csv",
        ["ERP batch", "goods receipt", "material", "units"],
        consumption,
    )
    table(
        box / "receiving crosswalk.csv",
        ["goods receipt", "vendor lot", "supplier"],
        receipts.values(),
    )
