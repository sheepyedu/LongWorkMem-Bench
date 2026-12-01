"""Public instruments. Operative clauses live at the point of authority for each decision."""

from .business import CLIENTS, NAMES, notice_address
from .settlement import account, allocation


def issue(root, put, table, history):
    put(
        root,
        "loan/Helios framework.md",
        """Helios Manufacturing Services Agreement
Executed counterpart | Plant A | Quarter two

1. Parties and construction

1.1 Helios retains Meridian as an independent manufacturer. Each accepted purchase instruction creates a call under this agreement. Delivery to a distribution affiliate continues to discharge the original ordering entity's call. A sales representative may discuss delivery alternatives but cannot vary a signed commitment.

1.4 Control and territorial scope. The controlling enterprise is the party that holds the majority of voting rights at completion of an acquisition. A controlled buyer assumes the commercial class and domestic territory of its controlling enterprise on completion, even during the interval before a sales-system conversion. An expression of interest, proposed combination or agreement awaiting closing has no such effect. The registrar's endorsed closing book determines the transfer date.

2. Acceptance and ordering

The customer issues a purchase reference and scheduling releases a separate operating authority. Only a confirmed schedule at the plant binds a line. Submitting a forecast or distributing it to account managers does not reserve a machine. Quantities are priced per accepted call.

3. Accounts

Accounts records discounts on the open balance at the time the concession is granted. An internal receivable, a transmitted payment and an amount cleared at the bank are separate events. The parties retain the settlement reference corresponding to each credit actually transmitted.

4. Delivery

Each weekly call quotes its contribution and the agreed charge for an authorized delayed delivery. A revised forecast may be circulated to the customer without displacing an existing confirmed commitment. A change to the commitment must be separately authorized and served through the legal address on file.

5. Custody

Legal lends the signed counterpart for the opening review. The controller may retain workpapers, schedules and extracts. The original returns to custody at the end of the second shift. Later production releases rely on its signed provisions until a new instrument is both executed and effective.

6. Product acceptance

Customer acceptance follows the named facility, manufacturing account and effective release. A signed disposition acquired for a different facility can be evidence of a prior review but confers no authority on Plant A. The quality department records release decisions separately from commercial concessions.

7. Commercial adjustments

7.1 The price schedule applies to unfilled consideration after the effective commercial action. Amounts attributable to already accepted business remain in the historical filing. Open consideration is evidenced by the receivables controller's dated open-order schedule.

7.4 Commercial parity and most-competitive netting. When Meridian grants another domestic buyer in the first commercial class a reduction greater than eight percent against the published consideration, the same percentage reduction applies to all remaining Helios consideration. In determining the concession, aggregate the stated invoice discount with rebates and waived express charges and divide by list consideration before these concessions. Contingent proposals create no credit until accepted. Preserve the buyer's segment under section 1.4 even where its order retains a predecessor sales code.

8. Notices

Service addresses are those designated in the corresponding customer riders. Quality reference and delivery must be traceable to the event recorded in the plant file. Retaining the draft or addressing a sales employee fails to serve the customer's designated office.

9. Disruption

The receiving customer can rely on an issued declaration that the plant cannot cover its call. Allocated unaffected stock takes priority over a discretionary substitute. The customer has elected automatic cancellation when the plant declares a disruption despite sufficient allocated unaffected stock.

10. Survival

An amended scope affects only the instruments and effective windows it identifies. A prospective extension cannot cure a production issue made before its effective date.

11. Inspection

The parties retain the actual released batch and shipment references for dispute review. Later replacement of an operating workbook does not amend the signed production release.

12. Signatures

Authorized counterpart for Q2: Meridian commercial secretary and Helios purchasing counsel. Annexes A and C form part of this signed copy.

Schedule C | Line segregation
The plant shall leave two complete intervening shifts between a Vanguard Bio production release on a line and a following Helios release on that same line. Within-shift sequence matters. A cleaned line remains subject to this interval. Unaffected lines may continue operating. A segregation breach carries a stipulated USD 350,000 charge and rejection of the exposed batch; the dispatch desk blocks an unlawful release before manufacture where detected.""",
    )
    for c in CLIENTS:
        threshold, rate = allocation(c)
        put(
            root,
            f"loan/{c} account authority.md",
            f"Signed original | {NAMES[CLIENTS.index(c)]} appoints account {account(c)} to receive service credits. "
            f"The first {threshold} delayed calls settle at the base charge. From the following call onward increase each delayed call's own base charge by {rate} percent, rounded down to a whole dollar. "
            "Count in business-week order including supplementary calls. A rejected line or missing release is an unfilled call. Accepted hours refer to customer processing hours, excluding machine setup. "
            "Separate exceptional credits from ordinary service credits. Commercial parity is remitted in cash and must never enter a receivable credit twice.",
        )

        put(
            root,
            f"loan/{c} service rider.md",
            f"""Standing allocation rider | {NAMES[CLIENTS.index(c)]}

The holder recognizes instructions for the legal entity {c}. The operative service address is {notice_address(c)}. A sales contact may acknowledge a query without accepting service. Deliver a quality disruption declaration by the end of the recall shift, with the plant's signed quality report reference. The receiving office can reconcile a customer call only if the declaration identifies the affected legal entity.

A twenty-unit allocation from an unaffected lot is sufficient to discharge the reserved call. A signed hold on another customer's units is binding even when all units share a warehouse. For an uncovered call, timely proper service excuses the recall delay. For a covered call the customer's cancellation election under clause 14.3 is exercised upon service of an unfounded declaration. The delivery clerk retains the addressed original in the transaction ledger.""",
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
