"""Reconstruct the dealer's month-end exposure independently of the pricing service."""
from fractions import Fraction


def atoms(units, fixing, bps):
    gross = round(Fraction(units * fixing, 100))
    fee = round(Fraction(gross * bps, 10000))
    return {"gross_atoms": gross, "fee_atoms": fee, "net_atoms": gross - fee}


def spread(line, at, units, before_fx, after_fx, before_bps, after_bps, elected):
    output=[]
    for method, election in (("schedule", 0), ("indication", 0), ("signed", 0), ("signed", elected)):
        request={"unit_code": "USD", "rate_band": "retail", "base_units": units,
                 "first_mark": at-1, "second_mark": at, "basis": method, "commission_bps": election}
        report=line.request("price","valuation-bridge",request)
        rates=(election,election) if method=="signed" else (before_bps,after_bps)
        a,b = (atoms(units,fx,rate) for fx,rate in zip((before_fx,after_fx),rates))
        c,d = atoms(units,after_fx,rates[0]),atoms(units,before_fx,rates[1])
        amounts=report["contributions"]
        if amounts["denominator"]!=2 or [report[k] for k in ("before","after","fx_first","fee_first")] != [a,b,c,d]:
            raise ValueError("dealer's old and new considerations disagree with the filed circulars")
        for k in a:
            if (amounts["currency"][k],amounts["commission"][k],report["change"][k]) != (
                    c[k]-a[k]+b[k]-d[k],d[k]-a[k]+b[k]-c[k],b[k]-a[k]):
                raise ValueError("FX and fee contributions do not reconcile to the cash change")
        if report["first_rate"]!=rates[0] or report["second_rate"]!=rates[1]:
            raise ValueError("incorrect charge election on dealing sheet")
        output.append([method,election,report["first_authority"],report["second_authority"],
                       a["net_atoms"],b["net_atoms"],amounts["currency"]["net_atoms"],amounts["commission"]["net_atoms"]])
    margin=line.request("price","collateral-indication",{"base_units":units,"rate_band":"retail","unit_code":"USD",
                        "commission_bps":0,"committed_at":at-1,"posted_epoch":at})
    if any(margin[k]!=v for k,v in atoms(units,after_fx,after_bps).items()):
        raise ValueError("collateral desk did not use the latest published daily terms")
    return output


def write(stream,rows):
    stream.write("\nThe collateral desk resets its margin indication at the new fixing. The consideration bridge "
                 "explains the currency and commission effects in half-atoms, including their interaction.\n\n")
    stream.write("| Form | Election | Old authority | New authority | Old net | New net | Currency (half-atoms) | Commission (half-atoms) |\n")
    stream.write("|---|---:|---|---|---:|---:|---:|---:|\n")
    for row in rows:
        stream.write("| "+" | ".join(map(str,row))+" |\n")


class CreditOpinions:
    def __init__(self):
        self.lots={}
        self.first_case=None

    def close(self, line, sheets, sales, journal, cases, support_file):
        costs={case[3]:case for case in cases}
        records=[]
        for order, posting in zip(sales,journal,strict=True):
            key=tuple(order[k] for k in ("merchant_id","order_ref","market","currency"))
            terms={"reference":posting["journal_ref"],"sheet":sheets.last["seal"],"band":order["merchant_tier"],
                   "merchant":key[0],"booking":key[1],"market":key[2],"currency":key[3],
                   "committed_at":order["ingress_ts"],"face":order["gross_minor"],
                   "gross_atoms":abs(posting["gross_atoms"]),"fee_atoms":abs(posting["fee_atoms"])}
            if "commission_bps" in order:terms["commission_bps"]=order["commission_bps"]
            fixing,scheduled=sheets.rates[terms["band"],terms["currency"]]
            selected=terms.get("commission_bps",scheduled)
            if posting["kind"]=="confirm":
                if key in self.lots:
                    raise ValueError("fixture has more than one new sale on the same customer file")
                self.lots[key]=[terms,fixing,selected,0]
                continue
            original,old_fx,old_rate,used=self.lots[key]
            case=costs.pop(posting["position"])
            request={"sale":original,"credit":terms,"previously_used_face":used}
            got=line.request("price","credit-consideration",request)
            self.lots[key][3]+=terms["face"]
            if self.first_case is None:self.first_case=(request,got)
            def split(amount):
                face=original["face"]
                return round(Fraction(amount*(used+terms["face"]),face))-round(Fraction(amount*used,face))
            a=atoms(terms["face"],old_fx,old_rate)
            b=atoms(terms["face"],fixing,selected)
            c=atoms(terms["face"],fixing,old_rate)
            d=atoms(terms["face"],old_fx,selected)
            orig_list=atoms(original["face"],old_fx,old_rate)
            drawn={"gross_atoms":case[8],"fee_atoms":case[9],"net_atoms":case[8]-case[9]}
            if drawn["gross_atoms"]!=split(original["gross_atoms"]) or drawn["fee_atoms"]!=split(original["fee_atoms"]):
                raise ValueError("original journal share differs from the independent booking-office copy")
            share={"gross_atoms":split(orig_list["gross_atoms"]),"fee_atoms":split(orig_list["fee_atoms"])}
            share["net_atoms"]=share["gross_atoms"]-share["fee_atoms"]
            paid={k:terms[k] for k in ("gross_atoms","fee_atoms")}
            paid["net_atoms"]=paid["gross_atoms"]-paid["fee_atoms"]
            if got["cost_of_return"]!=drawn or got["credit_paid"]!=paid or got["face_after"]!=case[10]:
                raise ValueError("price opinion differs from the attached sale and signed credit")
            for field in drawn:
                expected={"original_off_schedule":2*(share[field]-drawn[field]),
                          "partial_lot_rounding":2*(a[field]-share[field]),
                          "currency":c[field]-a[field]+b[field]-d[field],
                          "commission":d[field]-a[field]+b[field]-c[field],
                          "credit_off_schedule":2*(paid[field]-b[field])}
                actual={k:v[field] for k,v in got["effect_numerators"].items()}
                if (actual!=expected or got["effects_denominator"]!=2 or
                        sum(actual.values())!=2*(paid[field]-drawn[field])):
                    raise ValueError("monthly pricing effects differ from the two archived fixings")
            records.append((got["purchase"],got["return"],old_fx,fixing,old_rate,selected,got["difference"]["net_atoms"],
                            *(got["effect_numerators"][k]["net_atoms"] for k in
                              ("original_off_schedule","partial_lot_rounding","currency","commission","credit_off_schedule"))))
        if costs:raise ValueError("an endorsed credit did not receive an opinion")
        # Subsequent circulars do not alter the terms of the first pair of submitted attachments.
        request,first=self.first_case
        if line.request("price","credit-consideration",request)!=first:
            raise ValueError("a later price publication revised an archived cash consideration")
        with support_file.open("a") as stream:
            stream.write("\nPrice review of the attached sale and credit. FX is quoted in ten-thousandths; fee rates in basis points. "
                         "The five effects are in half-atoms; their sum is twice the change in net accounting atoms. Off-schedule amounts compare the attached postings to their public sheets.\n\n")
            stream.write("| Sale key | Credit key | Sale FX | Return FX | Sale bps | Return bps | Net change | Original terms | Partial-lot rounding | FX effect | Fee effect | Credit terms |\n")
            stream.write("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n")
            for row in records:stream.write("| "+" | ".join(map(str,row))+" |\n")
