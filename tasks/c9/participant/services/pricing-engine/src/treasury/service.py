"""Customer-facing quotation detail desk, also used for bulk month-end imports."""
from datetime import date
from .allocations import Beneficiary,split,partial_reversal,residual_voucher
from .brackets import Bracket,Schedule
from .calendar import Interval,SettlementCalendar,CutoverTable
from .rational import Ratio,quantum


def allocate(store,r):
    items=[Beneficiary(v["account"],v["shares"],v["order"]) for v in r["beneficiaries"]]
    return {"allocated":split(r["amount"],items)}


def reversal(store,r):
    return {"reversed":partial_reversal(r["original"],r["credited_to_date"],r["requested"])}


def graduated(store,r):
    schedule=Schedule([Bracket(**v) for v in r["tiers"]],r.get("minimum",0),r.get("maximum"))
    return (schedule.graduated_charge(r["prior_volume"],r["principal"]) if r["mode"]=="graduated"
            else schedule.volume_charge(r["principal"],r["prior_volume"]))


def interval(store,r):
    rows=store.connect().execute("SELECT valid_from,rate_bps,authority FROM tariff WHERE band=? AND unit_code=?",
                                 (r["band"],r["currency"])).fetchall()
    series=CutoverTable([dict(v) for v in rows])
    return [{"from":w.first,"until":w.until,"rate_bps":v["rate_bps"],"authority":v["authority"]}
            for w,v in series.segments(Interval(r["from"],r["until"]))]


def convert(store,r):
    rate=Ratio.decimal(r["quoted_rate"])
    if r.get("inverse"):rate=rate.inverse()
    amount=quantum(rate*r["amount"],r.get("tick",1),r.get("rounding","even"))
    return {"amount":amount,"rate_num":rate.numerator,"rate_den":rate.denominator}


def clearing_day(store,r):
    desk=SettlementCalendar(r["calendar"],r["timezone"],frozenset(date.fromisoformat(v) for v in r.get("closed",[])),
                            r["close_hour"],r.get("close_minute",0))
    day=desk.value_day(r["committed_at"],r.get("lag",0))
    return {"value_day":day.isoformat(),"closes_at":desk.closing_instant(day)}


ROUTES={"/v1/allocations":allocate,"/v1/reversal-split":reversal,"/v1/graded-charge":graduated,
        "/v1/effective-segments":interval,"/v1/convert":convert,"/v1/value-day":clearing_day}
