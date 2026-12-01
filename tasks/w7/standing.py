"""Signed ordinary purchase programs at opening, before any later exercise or amendment."""

from .business import CLIENTS, NAMES, orders

NARRATIVES = {
    "C01": "Helios keeps regular volumes separate from later price protection. Its distribution affiliate can acknowledge receipt. Commercial concessions still belong to the entity identified by the framework and the open calls in Treasury's book. The release below is the standing industrial call. The open consideration under the parity instrument covers a wider book than this schedule's line contribution.",
    "C02": "Estuary reserves one receiving appointment for each ordinary call. The port clerk may accept a sealed movement against it. A supplier change needs the quality authorization actually executed for Estuary and the facility making the delivery. A purchasing acknowledgment alone cannot change the receiving site's release. The account sends genuine disruption notices to the contract office specified in its service rider.",
    "C03": "Peregrine orders regular calls under this schedule and keeps a separate reservation for expansion. Its reserved commercial base and its ordinary operating hours serve different purposes. Only the signed quantity schedule establishes the expansion base. A later exercise adds an identifiable supplementary movement, with its own contribution and its own delay charge. It does not amend an earlier ordinary receipt.",
    "C04": "Vanguard requires the operating record to identify the actual machine that received its job. A planned move written in a local workbook carries no released capacity until the desk accepts it. Another customer's line restriction can depend on the completed release. A refusal leaves the equipment record clear and the customer call open for its contractual delay charge.",
    "C05": "Foreland's receiving store holds stock in its own name. It does not share that right with another account merely because the cartons bear the same supplier mark. A controller reviewing a shortage must reconcile the pledged quantity against the outstanding call. A notice asserting that Foreland is uncovered has legal effect when the customer office receives it.",
    "C06": "Nordic bought commercial supply for the site named here. The group also runs an Ohio program with its own signatories and manufacturing restrictions. The two sites exchange operating information and use similar product names. Attachments signed for the Ohio program retain that territorial scope unless both parties execute an amendment effective at the receiving plant.",
    "C07": "Kyoto's destination office buys under the export program. A current quotation can change expected commercial contribution without converting the buyer into a domestic account. The credit controller records a real accepted concession as a trading event and preserves its scope for the quarter reconciliation. The notice office remains responsible for formal service.",
    "C08": "Severn's purchasing team and the site quality officer maintain separate files. Purchasing may ask for a renewed deviation without acquiring release authority. The site controller checks the signed term and the facility that can actually consume the substitute. A discussion about a future extension is kept with the existing case to explain the request.",
    "C09": "Apex kept its operating code through a change in group administration. Sales can continue booking shipments under that code while commercial authority follows the completed ownership record. The desk must preserve actual purchase and disposition dates if a later customer asks whether a concession entered the account. Forecast enquiries do not create extra ordinary calls.",
    "C10": "Danube buys for an overseas receiving account. Its shipping reference can appear on a domestic carrier movement before the exported delivery closes. The carrier's location does not establish the commercial customer or transform a domestic movement into an eligible export entry. Reconcile the operating call separately from any customs submission.",
}


def issue(root, put):
    for job in orders(1):
        client = job.client
        name = NAMES[CLIENTS.index(client)]
        put(
            root,
            f"loan/{name} ordinary calls.md",
            f"{name} | Quarterly ordinary purchase program\nExecuted by the buyer and Plant A before opening\n\n"
            + NARRATIVES[client]
            + f"\n\nSigned operating schedule\n\nThe buyer calls one {job.family} movement of {job.hours} operating hours "
            f"in each of weeks 1 through 12. The agreed trading contribution is USD {job.margin:,} upon acceptance. "
            f"An unfilled ordinary call carries a base delay charge of USD {job.delay:,}. "
            "The separate account authority governs escalation. The scheduling desk issues the buyer's PO, routing authority "
            "and corresponding commercial record for the specific call. Where supplemental business is actually agreed, "
            "the resulting release is additional to this ordinary program.",
        )
