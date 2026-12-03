from platform_runtime.httpd import Conflict


def attach(db, packet):
    claim_id=packet.get("claim_id")
    if claim_id is None:return
    if packet["kind"]!="reverse":raise ValueError("only reversals can use correction authority")
    authority=db.execute("SELECT customer,booking,amount,status FROM settlement_claim WHERE claim_id=?",(claim_id,)).fetchone()
    if not authority or authority["status"]!="posted":raise Conflict("correction is not released")
    if (authority["customer"],authority["booking"],authority["amount"])!=(packet["cohort"],packet["booking_ref"],packet["quote"]["gross_atoms"]):
        raise Conflict("released correction does not match cash movement")
    prior=db.execute("SELECT journal_ref FROM claimed_posting WHERE claim_id=?",(claim_id,)).fetchone()
    if prior and prior["journal_ref"]!=packet["journal_ref"]:raise Conflict("correction authority was already used")
    db.execute("INSERT OR IGNORE INTO claimed_posting VALUES(?,?)",(claim_id,packet["journal_ref"]))
