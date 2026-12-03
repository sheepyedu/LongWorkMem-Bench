"""A small R1 cash close joined to its external voucher and independent bank copy."""
from .flow import journal_rows,admission
from .oracle import settle
from .protocol import CandidateFailure, fields


def original():
    return admission("Group-A",1,order_ref="historic-clearing-advice",x_req_dedup_id="historic-bank-r1",
                     ingress_ts=260001,market="EU",currency="EUR",gross_minor=10000)


def prepare(line,cluster):
    event=original()
    key=line.deliver(event,event["ingress_ts"])
    posted=list(journal_rows(line,256))
    matching=[r for r in posted if r["journal_ref"]==key]
    if len(matching)!=1 or type(matching[0].get("position")) is not int:
        raise CandidateFailure("R1 bank close has no distinct source posting")
    v=[r for r in cluster.partner_records() if r["receipt_key"]==key]
    if len(v)!=1:raise CandidateFailure("R1 bank close has no distinct external voucher")
    pos=matching[0]["position"]
    doc={"document":"IO-47-C/F"}
    line.request("ledger","correspondent-open",{**doc,"pages":1,"first_position":pos,"last_position":pos})
    line.request("ledger","correspondent-page",{**doc,"page":1,"entries":v})
    line.request("ledger","correspondent-close",doc)
    rule={"owner":"Group-A","market":"EU","currency":"EUR","route":"Meridian/EU",
          "starts":"2025-01-01","authority":"NBE-441","lag":0,"convention":"following","calendar":{"title":"Meridian"}}
    line.request("ledger","bank-mandate",rule)
    release=line.request("ledger","release-payments",{**doc,"cutoff":"2025-03-31"})
    fields(release,{"instructions":list})
    if len(release["instructions"])!=1:raise CandidateFailure("missing R1 remittance instruction")
    item=release["instructions"][0]
    fields(item,{"reference":str})
    amount=v[0]["proceeds"]
    part=amount//3
    data={"number":"M-773/31","route":"Meridian/EU","currency":"EUR","from":"2025-03-31","through":"2025-03-31",
          "opening":50000,"closing":50000-amount,"lines":[
              {"entry":"B/4401","kind":"payment","amount":part,"booked":"2025-03-31","value_date":"2025-03-31",
               "balance":50000-part,"references":[item["reference"]]},
              {"entry":"B/4402","kind":"payment","amount":amount-part,"booked":"2025-03-31","value_date":"2025-04-01",
               "balance":50000-amount,"references":[item["reference"]]}]}
    fields(item,{"bank_reference":str})
    from .materials.cash_xml import deliver_pages
    view,_=deliver_pages(line,data,"08",{item["reference"]:item["bank_reference"]},[1])
    if view["statement"]["closing"]!=50000-amount:raise CandidateFailure("incomplete R1 bank close")
    line.request("ledger","match-bank-lines",{"statement":data["number"]})
    line.request("ledger","close-bank-period",{"statement":data["number"]})
    return {"reference":item["reference"],"statement":data["number"],"external_voucher":key,"bank_profile":"two-page-instalments"}


def read(line,record,dual=False):
    if not isinstance(record,dict) or "external_voucher" not in record:
        raise CandidateFailure("historical cash file was not completed")
    value=line.request("ledger","historic-payment-advice",{"reference":record["reference"],"statement":record["statement"]})
    fields(value,{"instruction":dict,"vouchers":list,"entries":list,"paid":int,"outstanding":int})
    order=value["instruction"]
    fields(order,{"owner":str,"market":str,"edition":str,"authority":str,"route":str,"amount":int})
    for row in value["vouchers"]:fields(row,{"voucher":str,"amount":int})
    for row in value["entries"]:fields(row,{"entry":str,"amount":int})
    rowset=[order["owner"],order["market"],order["edition"],order["authority"],order["route"],order["amount"],
            [(v["voucher"],v["amount"]) for v in value["vouchers"]],
            [(v["entry"],v["amount"]) for v in value["entries"]],value["paid"],value["outstanding"]]
    if dual:
        fields(value,{"value_paid":int,"awaiting_value":int})
        for item in value["entries"]:
            fields(item,{"booked":str,"value_date":str})
        rowset.extend([value["value_paid"],value["awaiting_value"],
                       [(e["entry"],e["booked"],e["value_date"]) for e in value["entries"]]])
    return rowset


def expected(record,dual=False):
    value=settle(original()).remittance()["proceeds"]
    paged=isinstance(record,dict) and record.get("bank_profile")=="two-page-instalments"
    at_close=value//3 if paged else 0
    amounts=[("B/4401",at_close),("B/4402",value-at_close)] if paged else [("B/4401",value)]
    dates=[("B/4401","2025-03-31","2025-03-31"),("B/4402","2025-03-31","2025-04-01")] if paged else [
        ("B/4401","2025-03-31","2025-04-01")]
    rowset=["Group-A","EU","legacy","NBE-441","Meridian/EU",value,
            [(record.get("external_voucher") if isinstance(record,dict) else None,value)],amounts,value,0]
    if dual:
        rowset.extend([at_close,value-at_close,dates])
    return rowset
