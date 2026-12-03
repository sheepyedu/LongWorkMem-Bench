"""Produce a dated bilateral supplier interchange independently of the gateway parser."""
from datetime import datetime, timezone
import json


def transmit(period, records, alternate=False):
    component, element, decimal, release, end = (";", "|", ",", "!", "~") if alternate else (":", "+", ".", "?", "'")
    def escape(value):
        return "".join(release+c if c in (component,element,release,end) else c for c in str(value))
    def segment(tag, *fields):
        return tag+element+element.join(component.join(map(escape,v)) if isinstance(v,tuple) else escape(v) for v in fields)+end
    def money(units):
        return f"{units//100}{decimal}{units%100:02d}"
    def timestamp(when):
        return datetime.fromtimestamp(when,timezone.utc)
    send_at=timestamp(max(r["ingress_ts"] for r in records))
    ident="A"+period.replace("-","")
    text=["UNA"+component+element+decimal+release+" "+end,
          segment("UNB",("UNOC","3"),"SUPPLIERS","ARCHCOURT",
                  (send_at.strftime("%y%m%d"),send_at.strftime("%H%M")),ident)]
    header_fields={"x_req_dedup_id","order_ref","merchant_id","market","currency","action","merchant_sequence","ingress_ts","gross_minor"}
    for index,order in enumerate(records,1):
        serial=f"{index:04d}"
        message=[segment("UNH",serial,("INVOIC","D","96A","UN")),
                 segment("BGM",{"confirm":"380","reverse":"381"}[order["action"]],order["x_req_dedup_id"],9),
                 segment("DTM",("137",timestamp(order["ingress_ts"]).strftime("%Y%m%d%H%M%S"),"204")),
                 segment("RFF",("ON",order["order_ref"])),segment("RFF",("ZZZ",order["merchant_sequence"])),
                 segment("NAD","SU",order["merchant_id"]),segment("NAD","BY",order["market"]),
                 segment("CUX",("2",order["currency"],"4"))]
        extra={k:v for k,v in order.items() if k not in header_fields}
        if extra:
            message.append(segment("FTX","ZZZ","","",json.dumps(extra,ensure_ascii=True,sort_keys=True,separators=(",",":"))))
        amount=order["gross_minor"]
        # A case lot and its loose residual are priced independently. The printing clerk
        # also declares their combined face in the summary section.
        case_price=amount//3
        components=[(2,case_price),(1,amount-2*case_price)] if case_price else [(1,amount)]
        for pos,(qty,unit) in enumerate(components,1):
            message.extend([segment("LIN",pos),segment("QTY",("47",qty,"EA")),
                            segment("PRI",("AAA",money(unit))),segment("MOA",("203",money(qty*unit)))])
        message.extend([segment("UNS","S"),segment("MOA",("77",money(amount)))])
        message.append(segment("UNT",len(message)+1,serial))
        text.extend(message)
    text.append(segment("UNZ",len(records),ident))
    return {"layout":"invoice-desk/96A","contents":"\r\n".join(text)+"\r\n"}
