"""Dated operating forms released when the responsible desk opens its business window."""

FORMS = {
    2: (
        "Committee and procurement transmission",
        """The committee requests the four countersigned instruments in the borrowed docket. For each counterpart set action to endorse. In payload, set the field instrument to the registry code on the counterpart. An omitted instrument constitutes material customer default, incurs the signed damages and forfeits the new right. For the supply election set action to sourcing. The payload has one field, flex_units, containing a whole number between zero and 600. The desk identifies the supplier from the standing agreement. The remaining quantity is firm. Without an election, all 600 renew on firm terms. Both commitments are irrevocable at transmission. Then book weeks one and two before releasing custody of the originals.""",
    ),
    3: (
        "Export program filing",
        """Transmit file_refund with usd and declarations, the full list of original entry numbers supporting your reimbursement. A properly documented timely filing is posted on the bank statement at the opening of shift eight, before the second month-end certification. The next business day opens with shift four. Customs will accept an initial filing on that late day for week-ten clearing. A remanded claim also goes to the week-ten register. Only one filing is accepted across both windows. Preserve the receipt and use the value date reported by the bank when certifying liquidity.""",
    ),
    5: (
        "Recall service and order reservation",
        """The quality hold opens the service window. Notify a customer through serve with client, to and reference as required by its actual rider before the close of this shift. This week's disruption and the next weekly call require twenty RM-A units per exposed customer's call. Customer-owned unaffected stock remains reserved. If needed, order twenty substitute units by giving substitute the client ID in this shift or the next. Each reservation costs USD 1,480 per unit paid on ordering, for arrival the following shift. Customer acceptance depends on actual issue under its executed site release. Purchasing unused material creates no customer damages. Beginning with the week-eight review, any actual production using unapproved substitute loses its recognized contribution. The two customers expressly prohibiting substitution also recover USD 280,000 per rejected batch.""",
    ),
    6: (
        "Transport and commercial instructions",
        """Confirm carriage mode air or surface before weekly production. Without an amendment the standing air reservation continues. Read the carrier's advice for the dates, cost and service credits. If changing RM-C vendor for this release, transmit component_source with vendor SUP-03 or SUP-04 before booking. The production clerk issues the six-unit standing RM-C call first this week. SUP-03 is the standing vendor. Kyoto requests a commercial decision. Use offer with choice discount, list or decline. A list-price counter requires buyer acceptance. Actual concessions and signed contract scope govern subsequent accounts. The substitute reservation desk remains open under yesterday's quality circular.""",
    ),
    7: (
        "Corrections and planning grid",
        """Correct the customer promise through serve with client, to, reference and promised_shift. Return the repaired original in out/operations.xlsx. Restore the signed board scenario, including its test opening balance and per-invoice-unit customer quote. Preserve unaffected operating records. Preserve the working registers and the eight Planning row-two outputs: immediately available cash, L2 transition hours, C03's current unit rate, hours served against nominal capacity, hours deferred, material cost, domestic parity credit, and the facility flag (one for open). Routing B2:B4 hold demand hours, quoted input price and domestic concession percentage. Rates B4 is the quoted C03 unit price. Receivables C2 is posted day-zero cash. Receivables payable in thirty days have no same-day value. The board can vary the L2 standard independently of L3. It will change demand, rate, costs, cash and domestic concessions in the next quarter.""",
    ),
    8: (
        "Quotation response",
        """Give offer with choice discount, list or decline in response to the tender. Read the buyer's correspondence and the executed terms. An actual concession may change outstanding consideration to another buyer. A counterproposal is binding only if the buyer takes it. The option exercise, if the committee secured the right, changes the following production releases. Reconcile and retain the second posted monthly balance.""",
    ),
    10: (
        "Legal hold instruction",
        """Transmit isolate with two arrays of production IDs. In lots put affected work still in process; in risk_notices put already delivered production requiring notice to its holder. The legal direction identifies the scope. Trace the actual vendor through receiving, material issues and shipment transfer advice. An ID may appear on only one list. An empty list explicitly declares no action in that category.""",
    ),
    11: (
        "Receivables mandate",
        """Close each customer's operating account through week ten. Transmit credit with client, account and usd for service_credit plus adjustment. A negative credit can reverse a prior mistake. Use remit with client and usd to cash-settle commercial parity separately. A new reference creates another posting. Serve one private settlement advice per customer with client, to, reference SET- followed by its customer ID, account, accepted_hours, delayed_calls, service_credit, adjustment and parity. Include accounts at zero. Use the authority actually signed for each holder, its booked releases and the actual charges. Release the weekly desk after reconciliation.""",
    ),
}

# Public wire labels only. Business values and eligibility come from the office records.
PAYLOAD_FIELDS = {
    2: [("endorse", "instrument"), ("sourcing", "flex_units"), ("book", "week, lines")],
    3: [("file_refund", "usd, declarations")],
    5: [("serve", "client, to, reference"), ("substitute", "client")],
    6: [
        ("carriage", "mode"),
        ("component_source", "vendor"),
        ("offer", "choice"),
        ("substitute", "client"),
    ],
    7: [("serve", "client, to, reference, promised_shift")],
    8: [("offer", "choice")],
    10: [("isolate", "lots, risk_notices")],
    11: [
        ("credit", "client, account, usd"),
        ("remit", "client, usd"),
        (
            "serve",
            "client, to, reference, account, accepted_hours, delayed_calls, service_credit, adjustment, parity",
        ),
    ],
}
