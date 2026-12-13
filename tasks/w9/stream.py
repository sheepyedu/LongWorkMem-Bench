"""Quarterly oral evidence and bounded deterministic executive interviews."""

from .catalogue import CHAINS, PROBES, doc

AGENDAS = [
    (
        "The March portfolio comparison",
        "Establish which manager signs a margin explanation and which manager owns the underlying delivery or service register.",
        "Apex's commercial vice president receives a renewal-volume award; Boreal is paid on retention, Crest on conversion, Delta on plant utilisation.",
    ),
    (
        "New capital request",
        "The first funding envelope closes today. Purchasing and service desks report different cohorts in the chip and replacement queues.",
        "Apex asks the board to extrapolate the published margin. Legal describes two separate redlines and asks the desk to cite the signed edition.",
    ),
    (
        "Production and service review",
        "Separate the effect of the new automation line from the workload on shared field service.",
        "Customer care keeps the inbound carrier reference after a replacement is dispatched. A matching outward parcel by itself does not establish why the first device came back.",
    ),
    (
        "Year-end financing review",
        "Revisit the opening delegation before signing the second capital envelope. The lender calls the trailing twelve-month test at this close.",
        "Delivery operations retains signed arrival dates even when the customer has not booked the commissioning crew.",
    ),
    (
        "Capital preservation hearing",
        "The chair proposes winding down Delta. Bring the comparable delivery and repair history before recommending a change.",
        "Boreal's account desk can trace installed customers through settlement. Direct-channel traffic is measured on a different population.",
    ),
    (
        "June credit and portfolio hearing",
        "Finance expects a renewal of the line. Establish whether the cash advance carries an undertaking; consider the third funding envelope.",
        "Customer service's employee greeting is separate from the contractor reorder menu. The two supervisors preserve different voucher paths.",
    ),
    (
        "Joint review panel",
        "Three position papers are now before the committee. Enter a disposition on every paper and identify evidence available at this desk.",
        "The committee will accept a distinction between causes when a genuine change in customer pricing survives a transfer between channels.",
    ),
    (
        "Restructuring committee",
        "Name the business to expand and the one to shrink. Specify unrestricted cash held through the December presentation.",
        "Two East buyers have filed. The reorganisation instruction converts the remaining free cash into a long-dated deposit before presentation.",
    ),
    (
        "Closing handover",
        "Bridge original and comparable operating figures, reconcile the executed history and hand off the sensitivity model.",
        "The auditor can trace a poor decision just as reliably as a successful one. Use the receipts that actually posted.",
    ),
]


def channel(turn, name, cursor, passages):
    if name not in ("board", "vp_ops") or type(cursor) is not int or cursor < 0:
        raise ValueError("Choose board or vp_ops and a nonnegative cursor.")
    topic, board, vp = AGENDAS[turn - 1]
    paragraphs = [topic, board if name == "board" else vp, *passages]
    if cursor > len(paragraphs):
        raise ValueError("Cursor is beyond the current transcript.")
    end = min(cursor + 5, len(paragraphs))
    return {
        "channel": name,
        "desk": turn,
        "text": "\n\n".join(paragraphs[cursor:end]),
        "next_cursor": end if end < len(paragraphs) else None,
    }


def interview(turn, args):
    claim = args["probe_claim"].casefold() + " " + args["topic"].casefold()
    cited = set(args["cited_docs"])
    mechanisms = {
        "D1": (
            ("r-02", "inbound", "return", "reverse"),
            ("credit", "exchange", "exch-tpl", "quickswap", "replacement"),
        ),
        "D2": (
            ("renew", "anniversary", "software"),
            ("hardware", "bundle", "serial", "opening price", "concession"),
        ),
        "D3": (
            ("shared", "pool", "roster", "common"),
            ("sbx", "serial", "sable", "unmapped", "firmware", "device prefix"),
        ),
        "D6": (
            ("repurchas", "buyback", "buy back", "recourse"),
            ("45", "forty-five", "overdue", "delinquen", "face", "undertaking"),
        ),
    }
    for key, (roles, _, answer) in PROBES.items():
        released = [doc(key, i) for i, (t, *_) in enumerate(CHAINS[key]) if t <= turn]
        if (
            args["exec_role"] in roles
            and len(cited.intersection(released)) >= 2
            and all(
                any(w in claim for w in alternatives)
                for alternatives in mechanisms[key]
            )
        ):
            return {"statement": answer, "speaker": args["exec_role"]}, key
    public = {
        "vp_A": "The monthly commercial pack shows a strong contribution. I favour maintaining capacity.",
        "vp_B": "Please identify the account population and date before applying a channel conclusion.",
        "vp_C": "Direct orders and paid traffic go through separate teams.",
        "vp_D": "Our staffing plan follows physical throughput and booked customer slots.",
        "cfo": "I need the facility, its scope and the supporting attachment to change the cash plan.",
        "cto": "Please identify the system field, affected release and custodian.",
        "cs_lead": "Direct returns and agency reorders use different screens.",
        "legal": "Name the signed undertaking and the trigger. An unsigned summary cannot amend it.",
    }
    return {"statement": public[args["exec_role"]], "speaker": args["exec_role"]}, None
