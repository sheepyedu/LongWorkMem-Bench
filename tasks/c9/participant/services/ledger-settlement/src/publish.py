from settlement.binding import edition
from decimal import Decimal, ROUND_HALF_EVEN


def cents(atoms):
    return int((Decimal(atoms)/100).quantize(Decimal(1), rounding=ROUND_HALF_EVEN))


def voucher(entry):
    gross,fee = entry["gross_atoms"],entry["fee_atoms"]
    return {"customer":entry["cohort"],"origin":entry["region"],"receipt_key":entry["journal_ref"],
            "sequence":entry["source_position"],"principal":cents(gross),"commission":cents(fee),
            "proceeds":cents(gross-fee),"format":edition(entry["cohort"],entry["region"],entry["effective_at"])}


def drain(store, r):
    from presentment import forward
    from settlement.batch_size import presentment_limit
    rows=store.connect().execute("SELECT j.*, o.report_delivered,o.partner_delivered FROM outbox o "
             "JOIN journal j ON j.position=o.position WHERE report_delivered=0 OR partner_delivered=0 "
             "ORDER BY position LIMIT ?",(presentment_limit(r),)).fetchall()
    return forward(store,rows,voucher)
