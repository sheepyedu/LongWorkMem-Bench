"""Compare the cashier's filed opinions to the original authorized trading rates."""
from ..oracle import even_divide


class PriceSheets:
    def __init__(self, line):
        self.scope=[{"band":band,"currency":currency} for band in ("enterprise","retail") for currency in ("EUR","USD")]
        self.series="Continental dealing office"
        self.last=line.request("price","issue-price-sheet",{"desk":self.series,"folio":"Continental founding schedule",
                                                          "subscriptions":self.scope})
        self.rates={("retail","EUR"):(10000,260),("retail","USD"):(9311,240),
                    ("enterprise","EUR"):(10000,110),("enterprise","USD"):(9311,100)}
        self.frozen=None

    def close(self,line,period,first,fixings,index):
        usd,retail,enterprise=fixings
        next_rates={(band,ccy):(usd if ccy=="USD" else 10000,retail if band=="retail" else enterprise)
                    for band,ccy in self.rates}
        form={"desk":self.series,"folio":"Continental "+period,"predecessor":self.last["seal"],"subscriptions":self.scope}
        new=line.request("price","issue-price-sheet",form)
        if line.request("price","issue-price-sheet",form)!=new:
            raise ValueError("one commercial filing gave different signed price sheets")
        if self.frozen:
            old_request,actual=self.frozen
            if line.request("price","sheet-opinion",old_request)!=actual:
                raise ValueError("an intervening filing rewrote the earlier cashier's opinion")
        rows=[]
        for i,item in enumerate(self.scope):
            pair=item["band"],item["currency"]
            units=8057+i*79+index*11
            election=0 if (i+index)%7==0 else None
            query={**item,"units":units,"commission_bps":election}
            def legal(terms):
                fx,fee=terms
                gross=even_divide(units*fx,100)
                charge=even_divide(gross*(fee if election is None else election),10000)
                return {"gross":gross,"commission":charge,"proceeds":gross-charge}
            before=legal(self.rates[pair]);after=legal(next_rates[pair])
            expected=[(self.last,first,before),(new,first-1,before),(new,first,after)]
            for cover,at,value in expected:
                original={**query,"sheet":cover["seal"],"committed_at":at}
                answer=line.request("price","sheet-opinion",original)
                if answer["amounts"]!=value or answer["sheet"]!=cover["seal"]:
                    raise ValueError("executed circular or historical commission election was lost")
                if i==0 and cover==new and at==first:self.frozen=original,answer
            comp=line.request("price","compare-price-sheets",{**query,"earlier":self.last["seal"],"later":new["seal"],
                                                              "from":first-1,"until":first+3600})
            dif=comp["differences"]
            if len(dif)!=1 or (dif[0]["from"],dif[0]["until"])!=(first,first+3600):
                raise ValueError("price comparison changed a previously contracted second")
            delta={k:v-before[k] for k,v in after.items()}
            if dif[0]["change"]!=delta or dif[0]["earlier_value"]!=before or dif[0]["later_value"]!=after:
                raise ValueError("price comparison differs from the signed dealing tape")
            rows.append((pair[0],pair[1],units,"table" if election is None else election,before["gross"],before["commission"],
                         after["gross"],after["commission"],delta["proceeds"]))
        headings=self.last["folio"],new["folio"]
        self.rates,self.last=next_rates,new
        return headings,rows
