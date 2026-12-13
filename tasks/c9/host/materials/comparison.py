"""Archive actual changes across two issued statements whenever an existing customer returns."""
from fractions import Fraction


class ReturningDesk:
    def __init__(self):
        self.previous={}

    def review(self,line,close):
        account=close["account"]
        previous=self.previous.get(account)
        self.previous[account]=close
        if previous is None:
            return []
        key=close["statement"]+"/change"
        request={"comparison":key,"earlier":previous["statement"],"later":close["statement"],"grain":"market"}
        receipt=line.request("report","attribute-change",request)
        by_field={field:close["totals"][field]-previous["totals"][field] for field in ("gross","fees","net","count")}
        if receipt["change"]!=by_field or receipt["earlier_basis"]!=previous["journal_proof"] or receipt["later_basis"]!=close["journal_proof"]:
            raise ValueError("market comparison disagrees with an original customer statement")
        rows=[]
        seen=set()
        offset=0
        while True:
            page=line.request("report","comparison-markets",{"comparison":key,"after":offset,"limit":1})
            if page["seal"]!=receipt["seal"]:
                raise ValueError("comparison edition changed between market cells")
            for cell in page["rows"]:
                market=cell["market"]
                if market in seen:
                    raise ValueError("market appeared twice in an account comparison")
                seen.add(market)
                before,after=cell["before"],cell["after"]
                for metric,series in (("gross","exact_gross"),("fees","exact_fees")):
                    left,right=before["count"],after["count"]
                    expected=(Fraction(after[metric],right)+Fraction(before[metric],left))*(right-left)/2 if left and right else 0
                    actual=next(r for r in cell["effects"] if r["kind"]=="volume")
                    if Fraction(*actual[series])!=expected:
                        raise ValueError("reported volume effect disagrees with period counts and cash")
                    if sum(r[metric] for r in cell["effects"])!=after[metric]-before[metric]:
                        raise ValueError("market explanation omits part of the customer cash change")
                for effect in cell["effects"]:
                    rows.append((account,previous["statement"],market,effect["kind"],effect["gross"],effect["fees"],effect["net"]))
            if page["next"] is None:
                break
            if page["next"]<=offset:
                raise ValueError("nonadvancing comparison page")
            offset=page["next"]
        if len(seen)!=receipt["cells"] or line.request("report","attribute-change",request)!=receipt:
            raise ValueError("signed account comparison is incomplete or was reissued")
        replay=line.request("report","comparison-reproduce",{"comparison":key})
        if replay["original"]!=receipt["seal"] or not replay["balanced"]:
            raise ValueError("cannot reproduce the issued change from its original two periods")
        return rows
