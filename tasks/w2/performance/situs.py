"""Eight disputed district assessments with separate registry, service and route exhibits."""

from ..materials import tables, write
from .cases import batches, serial
from .materials import archive_story


def tickets(b):
    case = b["case"]
    g = b["pool_number"]
    return dict(
        leaf=b["leaf"],
        option=serial("MAP", case, "actual"),
        alternative=serial("MAP", case, "proposed"),
        packet=serial("ADJ", case),
        amended=2500 + 2500 * (g % 5),
        forecast=22500 + 2500 * (g % 2),
        accepted="2025-09-18" if g % 2 == 0 else "2025-10-01",
    )


def publish(work, t):
    day = work / "inbox" / f"shift-{t:02}"
    core = [b for b in batches() if b["lane"] == 0]
    if t == 3:
        rows = []
        for b in core:
            d = tickets(b)
            rows.extend(
                [(d["option"], d["amended"]), (d["alternative"], d["forecast"])]
            )
        tables(
            day / "Tax map archive.xlsx",
            [("Boundaries", ("map_leaf", "district_fraction_ppm"), rows)],
        )
    elif t == 8:
        for b in core:
            d = tickets(b)
            paragraphs = [
                f"# Revenue protest: {b['invoice']} / September physical delivery",
                f"The seller closed the provisional district account against consignee {b['account']}. The county assessor reserved the place of delivery and served packet {d['packet']}. For September opening the existing signed offer remains the stipulated interim measure. No tax protest alters the seller's contract shipping charge.",
            ]
            for k in range(12):
                paragraphs.extend(
                    [
                        f"## Examination of shipment {k + 1} under depot file {b['leaf']}",
                        f"The agent offered to substitute map {d['alternative']} throughout the installation programme. The warehouse controller objected: the place of custody in a freight record may be the carrier's terminal rather than the destination for district assessment. Counsel asked for the inspection log and the enrolled order. No approval of that submission was entered at this hearing.",
                        archive_story(b, 16, 1, k),
                        archive_story(b, 32, 0, k),
                    ]
                )
            paragraphs.append(
                f"The completed survey on conveyance {b['leaf']} identifies map {d['option']} for the goods actually delivered. The different map proposed by the seller describes the collecting agent's staging depot. This is a finding of physical delivery, not a ruling on the period to which a correction applies."
            )
            write(
                day / "Boundary petitions" / (b["invoice"].replace("/", "_") + ".md"),
                "\n\n".join(paragraphs),
            )
    elif t == 9:
        rows = []
        for b in core:
            d = tickets(b)
            rows.extend(
                [
                    (d["packet"], b["leaf"], "DRAFT", "2025-09-01"),
                    (d["packet"], b["leaf"], "ENROLLED", d["accepted"]),
                ]
            )
            path = next(
                (day / "Adjudications").glob(b["rider"].replace("/", "_") + ".md")
            )
            parts = [
                "## Consolidated reasons on price, security and district protest",
                f"For packet {d['packet']}, the board accepts the surveyor's identified physical destination. The enrolled commencement date in the tax docket controls the first covered sale date (inclusive). Recompute September only if that sale falls in scope. Use the archived map rate for the surveyed destination; the interim offer still governs outside the period. A later signature cannot change the date specified in the enrolled commencement instrument.",
            ]
            # Reconcile actual case-specific supporting financial evidence and independent objections.
            for j in range(18):
                x = batches()[(j * 5 + b["pool_number"]) % 36]
                parts.extend(
                    [
                        f"### Comparable consignment {x['invoice']}, evidence sitting {j + 1}",
                        f"The examination concerned an agreement for {x['qty']} items at a face price of {x['unit']} cents per item. The production ledger identified a second figure of {x['accepted']} accepted items. The panel heard an argument for charging the whole movement and reducing it later when a warehouse hold expired. Under that approach the initial equipment consideration on this comparator would have been {x['qty'] * x['unit']} cents. On the accepted quantity it would have been {x['accepted'] * x['unit']} cents before the terms for included tax, district and any decree are considered. A comparison of those two numbers does not resolve either party's final entitlement.",
                        f"Settlement staff examined the claim for {x['request']} cents against facility {x['pool']}. The claimant treated the pool headroom as a separate personal guarantee for each consignee. The trustee objected that earlier deeds in the same facility can exhaust the reserve and a posted release counts once. The order requires the accountant to keep the opening snapshot, the later seniority register and the bank posting evidence separate when reproducing that waterfall. Neither the district assessment nor the general ledger's aggregate payable establishes what a particular beneficiary has already received.",
                        archive_story(x, 20, j, 2),
                    ]
                )
            with path.open("a") as f:
                f.write("\n\n" + "\n\n".join(parts) + "\n")
        tables(
            day / "Tax docket service.xlsx",
            [("Docket", ("packet", "leaf", "status", "first_covered_sale"), rows)],
        )
