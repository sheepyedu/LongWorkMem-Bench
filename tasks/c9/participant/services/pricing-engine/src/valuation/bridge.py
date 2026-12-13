"""Explain a change of consideration across two issued schedules using exact cash atoms."""
from dataclasses import dataclass

from .basis import Election, Principal, integer


from .cost_components import nearest, Amounts, decompose
from .cash_lot import CashLeg, proportion


def explain(store, data):
    from ratebook import row_at
    principal = Principal.read(data)
    begin = integer(data["first_mark"], "first mark")
    end = integer(data["second_mark"], "second mark")
    if begin > end:
        raise ValueError("valuation marks are not chronological")
    rules = {"schedule": Election.TABLE, "indication": Election.INDICATION, "signed": Election.INSTRUCTION}
    try:
        election = rules[data["basis"]]
    except (KeyError, TypeError) as exc:
        raise ValueError("unknown consideration basis") from exc
    db = store.connect()
    db.execute("BEGIN")
    try:
        old = row_at(store, principal.band, principal.denomination, begin)
        new = row_at(store, principal.band, principal.denomination, end)
        before = election.resolve(data, old["rate_bps"])
        after = election.resolve(data, new["rate_bps"])
        return {"first_authority": old["authority"], "second_authority": new["authority"],
                "first_rate": before, "second_rate": after, **decompose(principal, old, new, before, after)}
    finally:
        db.rollback()


def clause_value(face, exchange, bps):
    gross = nearest(face*100*exchange.numerator, exchange.denominator)
    return Amounts(gross, nearest(gross*bps,10000))


def cash_restatement(store, request):
    from dataclasses import asdict
    from publication.price_sheets import related_covers, seal
    from publication.terms import integral
    original, credit = (CashLeg.read(request[name]) for name in ("sale","credit"))
    if original.reference == credit.reference or not original.identifies_same_purchase(credit):
        raise ValueError("attachments must name distinct movements for the same customer purchase")
    if credit.date < original.date:
        raise ValueError("credit precedes its purchase commitment")
    used = integral(request.get("previously_used_face",0), "prior credited face", 0, original.face)
    if credit.face > original.face-used:
        raise ValueError("credit consumes more than the unreturned face")
    db=store.connect()
    db.execute("BEGIN")
    try:
        old_cover,new_cover=related_covers(db,original.sheet,credit.sheet)
        old=original.clause(db,old_cover)
        new=credit.clause(db,new_cover)
    finally:
        db.rollback()

    old_bps=old.basis_points if original.election is None else original.election
    new_bps=new.basis_points if credit.election is None else credit.election
    executed_share=proportion(original.amount,used,credit.face,original.face)
    list_share=proportion(clause_value(original.face,old,old_bps),used,credit.face,original.face)
    old_quote=clause_value(credit.face,old,old_bps)
    new_quote=clause_value(credit.face,new,new_bps)
    new_fx_with_old_fee=clause_value(credit.face,new,old_bps)
    old_fx_with_new_fee=clause_value(credit.face,old,new_bps)
    original_residual=list_share-executed_share
    rounding=old_quote-list_share
    return_residual=credit.amount-new_quote
    effects={
        "original_off_schedule":original_residual+original_residual,
        "partial_lot_rounding":rounding+rounding,
        "currency":(new_fx_with_old_fee-old_quote)+(new_quote-old_fx_with_new_fee),
        "commission":(old_fx_with_new_fee-old_quote)+(new_quote-new_fx_with_old_fee),
        "credit_off_schedule":return_residual+return_residual,
    }
    difference=credit.amount-executed_share
    if sum(effects.values(),Amounts(0,0)) != difference+difference:
        raise ArithmeticError("price considerations do not close to the cash attachments")
    reply={
        "purchase":original.reference,"return":credit.reference,
        "sale_sheet":original.sheet,"credit_sheet":credit.sheet,
        "sale_clause":old.document(),"credit_clause":new.document(),
        "sale_election":original.election,"credit_election":credit.election,
        "face_before":original.face-used,"face_after":original.face-used-credit.face,
        "cost_of_return":executed_share.wire(),"credit_paid":credit.amount.wire(),"difference":difference.wire(),
        "effects_denominator":2,"effect_numerators":{k:v.wire() for k,v in effects.items()},
    }
    # Seal both supplied attachments and the explanation, including legal identity and face.
    return {**reply,"statement_digest":seal([asdict(original),asdict(credit),used,reply])}
