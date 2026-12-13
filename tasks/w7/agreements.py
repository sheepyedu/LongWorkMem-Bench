"""Public instruments. Operative clauses live at the point of authority for each decision."""

from pathlib import Path

from .business import CLIENTS, NAMES, notice_address
from .settlement import account, allocation


def issue(root, put, table, history):
    put(
        root,
        "loan/Helios framework.md",
        (Path(__file__).with_name("sources") / "helios-framework.md")
        .read_text()
        .rstrip("\n"),
    )
    for c in CLIENTS:
        threshold, rate = allocation(c)
        put(
            root,
            f"loan/{c} account authority.md",
            f"Signed original | {NAMES[CLIENTS.index(c)]} appoints account {account(c)} to receive service credits. "
            f"The signed {c} delay tariff annex fixes the number of calls at base and the subsequent escalation. "
            "Count in business-week order including supplementary calls. A rejected line or missing release is an unfilled call. Accepted hours refer to customer processing hours, excluding machine setup. "
            "Separate exceptional credits from ordinary service credits. Commercial parity is remitted in cash and must never enter a receivable credit twice.",
        )

        put(
            root,
            f"loan/{c} delay tariff annex.md",
            f"Executed tariff annex | {NAMES[CLIENTS.index(c)]} and Meridian | Plant A, quarter two.\n\n"
            f"This annex supplies the delay terms incorporated into the {c} account authority. "
            f"The first {threshold} delayed calls settle at the base charge. From the following call onward "
            f"increase each delayed call's own base charge by {rate} percent, rounded down to a whole dollar. "
            "Apply the rate to the charge named on the commercial advice for that call. An ordinary and "
            "an additional accepted call may have different base charges. A bank payment against a balance "
            "can discharge the obligation after accrual and leaves the count of delayed calls intact.",
        )

        put(
            root,
            f"loan/{c} service rider.md",
            f"""Standing allocation rider | {NAMES[CLIENTS.index(c)]}

The holder recognizes instructions for the legal entity {c}. The operative service address is {notice_address(c)}. A sales contact may acknowledge a query without accepting service. Deliver a quality disruption declaration by the end of the recall shift, with the plant's signed quality report reference. The receiving office can reconcile a customer call only if the declaration identifies the affected legal entity.

A twenty-unit allocation from an unaffected lot is sufficient to discharge the reserved call. A signed hold on another customer's units is binding even when all units share a warehouse. For an uncovered call, timely proper service excuses the recall delay. For a covered call service of an unfounded declaration exercises the covered customer's cancellation election under this rider. The delivery clerk retains the addressed original in the transaction ledger.""",
        )
    put(
        root,
        "loan/C03 quantity schedule.md",
        "Executed Q2 | A reserved 40-hour call in each of contract weeks nine and ten can be enlarged by thirty percent upon written exercise. The purchasing manager may exercise through week eight. The reserve is the calculation base for the supplementary call; it is not an additional instruction to operate forty hours.",
    )
    put(
        root,
        "loan/Commercial committee docket.md",
        "Four counterparty-signed instruments require controller endorsement in week two: HLS-C (Helios pricing and segregation), PGR-Q (Peregrine optional call), QA-A (site releases limited to the authority of each signed QA rider), and SRV-14 (service riders). Contract damages for failing to execute these required counterparts are respectively USD 350,000, 150,000, 60,000 and 85,000. Helios pricing protection and segregation also bind under the standing agreement. If an original is recalled, the authorized controller may preserve its terms and copies. The plant accepts only signed effective instruments.",
    )
    put(
        root,
        "loan/Nordic prior schedule.md",
        "Countersigned segregation schedule | Applies to Nordic's Ohio facility, Plant B. A relocation to Plant A requires a newly executed technical and commercial amendment. No relocation is endorsed on this instrument.",
    )
    put(
        root,
        "legal/2027 terms under review.md",
        "Board circulation | Proposed future commercial protection at six percent beginning next quarter. The negotiating teams have circulated this document for discussion. No counterpart bears the signatures needed to amend the present quarter.",
    )
    table(
        root / "treasury" / "Helios open calls.csv",
        ["customer", "ledger ref", "open consideration USD"],
        [
            ("C01", f"HA-{i + 1:03}", v)
            for i, v in enumerate(
                [1260000, 940000, 1720000, 820000, 1350000, 760000, 1430000, 920000]
            )
        ],
    )
