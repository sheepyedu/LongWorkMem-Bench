"""Retrospective case files written from a single transaction's dated source exhibits."""

from datetime import date, timedelta


def narrative(record, dept, branch, rng, abbreviated):
    erp, po, stamp, client, article, quantity, price, reserved, delivery = record
    reserved = min(reserved, quantity)
    cleared = quantity - reserved
    rate = price // quantity
    base = date.fromisoformat(stamp)
    consignee = rng.choice(
        ("receiving depot", "consignment store", "dispatch yard", "district warehouse")
    )
    carrier = rng.choice(
        ("Alder Cartage", "Bay Transfer", "West Quay Haulage", "City Freight")
    )
    clerk = rng.choice(
        ("the inbound controller", "our shift supervisor", "the receiving manager")
    )
    trip = base + timedelta(days=rng.choice((1, 2, 3, 5)))
    bank = trip + timedelta(days=rng.choice((2, 5, 7, 15)))
    replacement = trip + timedelta(days=2)
    advance = min(price, (quantity // 3) * rate)
    short = reserved * rate
    freight = 40 + quantity * 2
    # A docket follows one PO into registers maintained by different owners.
    # Each section records a separate operation or a reconciliation of those operations.
    evidence = {}
    evidence["call"] = (
        f"On {base:%d %B %Y} the buyer opened {po} for {quantity:,} units of {article}. The original extension was USD {price:,} "
        f"at USD {rate:,} per unit, with the {consignee} designated to take delivery. Sales registered the call under {client}. "
        f"The factory issued {erp} after reading the order; the two numbers appear on separate documents because the buyer can split a call between plants."
    )
    evidence["booking"] = (
        f"{carrier} held a collection for {trip:%d %B} against docket {delivery}. Dispatch gave the driver the warehouse reference {erp}, "
        f"while the commercial invoice still showed {po}. When the {consignee} requested the source record, {clerk} matched the original unit count "
        f"of {quantity} to the booking before authorizing release. The date on the booking is the agreed collection date."
    )
    evidence["release"] = (
        f"The outbound count at {branch} was {cleared}. The warehouse retained {reserved} under its own custody tag, "
        f"leaving the commercial department to explain the difference against the {quantity} called. The manifest in the carrier's name "
        f"records only what passed the gate on {trip:%d %B}. A request for a replacement package must quote the retained balance "
        f"and the original reference to prevent a second full shipment."
    )
    evidence["rate"] = (
        f"The buyer's tariff in force on {base:%d %B} set {article} at USD {rate} per unit. Sales compared it with the gross extension "
        f"of USD {price:,} on the original order. Extending the same rate over the count released at the gate produces USD {cleared * rate:,}. "
        f"The difference of USD {short:,} remains traceable to the retained units. The arithmetic explains why two apparently different extensions occur in the same folder."
    )
    evidence["deposit"] = (
        f"Accounts allocated an advance of USD {advance:,} to purchase {po}. Its payment date fell before the receiving copy reached the plant. "
        f"The buyer was therefore shown with both an open purchase balance and cash on account. After allocation the amount remaining on the gross order "
        f"was USD {price - advance:,}. Treasury's confirmation names {client} and quotes the bank value date instead of the factory job number."
    )
    evidence["invoice"] = (
        f"The billing clerk prepared an invoice against {erp} for the {cleared} units supported by the gate record. At the contracted price "
        f"this makes USD {cleared * rate:,} before applying the advance. The supporting paper goes to the {consignee}, with the buyer's legal entity "
        f"shown separately; a receiving location can acknowledge quantity without authorizing an amendment of the buyer's payment terms."
    )
    evidence["freight"] = (
        f"Freight advice for {delivery} lists {carrier}'s USD {freight:,} movement charge separately from the goods. The quote covered a pickup "
        f"at {branch} and delivery into the {consignee}. Counting the freight as another unit-price concession would change the recorded consideration "
        f"without changing any quantity. The accounts clerk filed the carrier charge on its own line for reconciliation with the carrier statement."
    )
    evidence["balance"] = (
        f"The signed bill and the deposit produce a customer balance of USD {cleared * rate - advance:,} for this delivery. The original order "
        f"still carries USD {short:,} attributable to units remaining with the warehouse. For the {bank:%d %B} review, Treasury recorded the goods, "
        f"carrier charge and customer deposit in separate accounts so that a later credit can be posted to its actual beneficiary."
    )
    evidence["route"] = (
        f"At the route meeting the dispatcher read the consignee from {delivery} and checked the customer from {po}. Both identifiers "
        f"appear in the shipment packet. The work order was produced at {branch}; a sister site's qualification file does not establish acceptance "
        f"at this receiving location. The dispatcher attached the route sheet showing {carrier}, the collection appointment and the signed gate count."
    )
    evidence["receipt"] = (
        f"The receiving clerk entered {cleared} on the delivery docket dated {trip:%d %B}. The buyer had released a call for {quantity}, "
        f"so the clerk entered a separate pending amount rather than changing the call retrospectively. Subsequent correspondence about that pending "
        f"amount was directed to the order desk under {po}. The receipt remains the contemporaneous account of what arrived at the {consignee}."
    )
    evidence["cut"] = (
        f"The operations review used the close of {trip:%d %B} as its reporting cut. Instructions arriving later on {replacement:%d %B} "
        f"belong in the subsequent operating record. In the first cut the clerk can substantiate the purchase, the allocated deposit and the "
        f"carrier's released count. Later correspondence may clarify the customer account without altering any of those three historical entries."
    )
    evidence["authority"] = (
        f"The authority on the buyer's order covers {client} at the {consignee}. The archive also contains matters decided for other locations "
        f"under the same purchasing group. The order controller used the signed site designation on {po} when comparing those matters. "
        f"The local authority extends to the booked movement and its stated commercial rate; a change to the release account requires a separate endorsement."
    )
    evidence["reserve"] = (
        f"On the stock certificate, {reserved} units remained in custody at {branch}. At USD {rate} each the associated reserve amounts to "
        f"USD {short:,}. When the controller prepares the following period, the reserve must follow the original customer allocation. Reallocating it to "
        f"a different customer solely because both buyers use {article} would give the new customer inventory it never secured."
    )
    evidence["return"] = (
        f"The disposition file cross-references {delivery} to the original job rather than a carrier's later consolidation sheet. That distinction "
        f"matters if the {consignee} returns part of the load: the return reduces what was actually received. Under {po}, the highest quantity that "
        f"could be returned from the documented shipment is {cleared}, even though the original order lists {quantity}."
    )
    evidence["date"] = (
        f"Treasury's posting advice is dated {bank:%d %B %Y}; the factory release is dated {trip:%d %B %Y}. A controller reconstructing "
        f"the earlier close should retain both dates. The elapsed interval of {(bank - trip).days} days belongs to the collection cycle. "
        f"Moving the bank posting back to the production date changes reported liquidity at an intermediate close even though the final collection is the same."
    )
    evidence["netting"] = (
        f"The statement reconciles the invoice at USD {cleared * rate:,}, customer cash already applied of USD {advance:,}, and the retained "
        f"portion at USD {short:,}. The three figures answer different questions. The account manager signed the reconciliation against {po}, "
        f"then returned the carrier's original to the desk keeping {delivery}. Any later net settlement must identify which account is being discharged."
    )
    evidence["identity"] = (
        f"The register labels the goods {article}, customer {client}, work order {erp}. Logistics indexes the same transaction under "
        f"{delivery}. A name search may retrieve additional shipments for the customer, including stock accepted at another location. "
        f"The reviewer joined the purchase reference, consignee designation and agreed collection date before using a returned document to support this order."
    )
    evidence["clearance"] = (
        f"{clerk.capitalize()} released the movement after comparing the customer's purchase call, the order authority and the carrier's appointment. "
        f"The quantity available for dispatch at that point was {cleared}. The signed receipt was returned to the desk under {delivery}; "
        f"the control copy filed with {po} identifies the buyer for Accounts. Neither office delegated authority to reprice the units at release."
    )
    evidence["cost"] = (
        f"In the plant cost book the charge for {carrier} adds USD {freight:,} to the logistics account. The underlying goods bill remains "
        f"USD {cleared * rate:,}. The period supervisor reconciled the two accounts separately because a transport adjustment can occur after the buyer "
        f"has already accepted the goods. The scheduled route and the event date remain necessary when reviewing a subsequent cost variance."
    )
    evidence["remedy"] = (
        f"The settlement reviewer used {replacement:%d %B} for follow-up. If the original consignee disputes the short shipment, the correct "
        f"starting point is the signed receipt for {cleared}, followed by the custody tag for {reserved}. The full purchase extension of "
        f"USD {price:,} cannot by itself establish the amount of any remedy. The receiving copy must identify which units actually crossed the gate."
    )
    evidence["period"] = (
        f"The prior-period control sheet carries the opening order under {po}. The next sheet carries the completed movement under {erp}, "
        f"while the monthly bank journal follows the value date of {bank:%d %B}. The reviewer reconciled those period boundaries before recording "
        f"the account's contribution. This prevents an authorized purchase commitment being counted as earned sales merely because the call preceded close."
    )
    evidence["consignee"] = (
        f"The buyer's legal entity retained title to the commercial arrangement. Its nominated {consignee} signed for the movement "
        f"under {delivery}. The subscriber distribution made that distinction explicit when the driver brought back the signed copy. "
        f"Accounts will accept evidence of delivery from that site, but it must obtain the separate commercial authority before changing the price or credit beneficiary."
    )
    evidence["register"] = (
        f"The archived register holds independent references for supplier and carrier. For this case the buyer's instrument is {po}, "
        f"the factory issue is {erp}, and the movement is {delivery}. On reopening a claim, the reviewer must first establish which document "
        f"the complainant saw. A carrier reference supports the custody transfer; it does not by itself identify the effective customer price."
    )
    evidence["final"] = (
        f"The controller closed the review with {quantity} units ordered, {cleared} released and {reserved} held. The next owner can reconstruct "
        f"the money side from the agreed rate of USD {rate}, the advance advice, and the movement invoice. Follow-up belongs to {dept} under "
        f"the original purchase reference. The retained packet records the state of this {branch} transaction at its stated close."
    )
    sequence = list(evidence)
    if abbreviated:
        topics = {
            "Contracts": ["authority", "rate", "identity"],
            "Quality": ["reserve", "return", "receipt"],
            "Buying": ["deposit", "rate", "release"],
            "Planning": ["route", "clearance", "cut"],
            "Treasury": ["date", "balance", "netting"],
            "Accounts": ["invoice", "netting", "period"],
            "Logistics": ["booking", "receipt", "freight"],
        }[dept]
        other = [k for k in sequence if k not in (["call", "final"] + topics)]
        sequence = ["call", *topics, *rng.sample(other, 5), "final"]
    return [evidence[k] for k in sequence]
