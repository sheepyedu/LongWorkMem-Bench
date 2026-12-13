from dataclasses import asdict
import json
from platform_runtime.httpd import Conflict
from .contract import Nomination, packed, seal
from .entitlement import Entitlement
from .register import read


def nominate(store, data):
    nomination = Nomination.read(data)
    form = asdict(nomination)
    identity = seal(form)
    with store.write() as db:
        known = db.execute("SELECT * FROM forward_ticket WHERE ticket=?", (nomination.ticket,)).fetchone()
        if known is not None:
            if known["identity"] != identity:
                raise Conflict("nomination ticket already used for different terms")
            return json.loads(known["receipt"])
        row = read(db, nomination.offer_seal)
        document = json.loads(row["document"])
        terms = document["terms"]
        if row["closed_at"] is not None:
            raise Conflict("the forward book no longer accepts new nominations on this offer")
        if not terms["quoted_at"] <= nomination.committed_at < terms["expires_at"]:
            raise Conflict("booking outside the offer's acceptance window")
        committed, recent = db.execute("SELECT coalesce(sum(units),0),max(committed_at) FROM forward_ticket WHERE offer_seal=?",
                                       (row["seal"],)).fetchone()
        if recent is not None and nomination.committed_at < recent:
            raise Conflict("nomination precedes the last binding instruction")
        if nomination.units > terms["units"] - committed:
            raise Conflict("unfilled forward quantity is insufficient")
        duplicate = db.execute("SELECT ticket FROM forward_ticket WHERE merchant=? AND sequence=?",
                               (terms["merchant"], nomination.sequence)).fetchone()
        if duplicate:
            raise Conflict("customer sequence already committed to another nomination")
        entitlement = Entitlement.from_offer(document)
        tranche = entitlement.slice(committed, nomination.units)
        receipt = {
            "instruction": form, "merchant": terms["merchant"], "market": terms["market"],
            "currency": terms["currency"], "before_units": committed, "remaining_units": terms["units"]-committed-nomination.units,
            "basis": {**tranche.amounts(), "effective_from": document["basis"]["effective_from"],
                      "rate_origin": document["basis"]["rate_origin"]},
            "dealer": terms["dealer"], "authority": terms["authority"],
        }
        receipt["receipt"] = seal(receipt)
        db.execute("INSERT INTO forward_ticket VALUES(?,?,?,?,?,?,?,?)",
                   (nomination.ticket, nomination.offer_seal, terms["merchant"], nomination.sequence,
                    nomination.committed_at, nomination.units, identity, packed(receipt)))
        return receipt
