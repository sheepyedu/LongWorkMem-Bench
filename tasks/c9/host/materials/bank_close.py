"""Historical correspondent's separate bank statement writer and control totals."""
from collections import defaultdict
from datetime import date,timedelta
from .value_desk import ValueDesk
from . import bank_status
from .activity_tape import import_original
from .cash_xml import build as bank_message, deliver_pages


class CashOffice:
    def __init__(self):
        self.closes={}
        self.routes={}
        self.previous_proofs={}
        self.previous_transfers={}
        self.value_desk=ValueDesk()

    def authority(self,line,owner,market,period,idx):
        route="Harbour-EUR" if idx>=9 and market=="EU" else "Continental-EUR"
        scope=(owner,market)
        if self.routes.get(scope)!=route:
            rule={"owner":owner,"market":market,"currency":"EUR","route":route,
                  "authority":f"CB/{period}/{owner}/{market}","starts":period+"-01","lag":1,
                  "convention":"following","calendar":{"title":"Correspondent clearing","weekend":[5,6]}}
            line.request("ledger","bank-mandate",rule)
            self.routes[scope]=route
        return route

    def settle(self,line,period,idx,cutoff,document,vouchers):
        amounts=defaultdict(int)
        routes={}
        for v in vouchers:
            key=(v["customer"],v["origin"],v["format"])
            amounts[key]+=v["proceeds"]
            if key not in routes:
                routes[key]=self.authority(line,key[0],key[1],period,idx)
        release=line.request("ledger","release-payments",{"document":document,"cutoff":cutoff})
        by_scope={(v["owner"],v["market"],v["edition"]):v for v in release["instructions"]}
        if set(by_scope)!=set(amounts):raise ValueError("release omitted a signed partner desk")
        aliases={row["reference"]:row["bank_reference"] for row in release["instructions"]}
        files=defaultdict(list)
        for scope,amount in sorted(amounts.items()):
            record=by_scope[scope]
            if record["amount"]!=amount or record["route"]!=routes[scope]:
                raise ValueError("internal remittance disagrees with external signed value or authority")
            if amount:
                files[record["route"]].append((record["reference"],amount))
        result=[]
        for route,items in sorted(files.items()):
            letters=None
            if idx in (2,7,12,17) and any(value>0 for _,value in items):
                letters=bank_status.evidence(line,period,idx,cutoff,document,route,release["instructions"])
            closing=self.statement(line,period,idx,cutoff,route,items,aliases)
            if letters:
                closing["payout_status"]={"outbound":letters["outbound"],"bank_notice":letters["report"],
                    "status_seal":letters["status_seal"],"cash":bank_status.paid(line,letters)}
            result.append(closing)
        for old,proof in self.previous_proofs.items():
            again=line.request("ledger","close-bank-period",{"statement":old})
            if again["proof"]!=proof:raise ValueError("later cash activity rewrote a historical bank close")
        return result

    def statement(self, line, period, idx, cutoff, route, items, aliases):
        reference=f"{route}/{period}"
        booked=(date.fromisoformat(cutoff)+timedelta(days=10)).isoformat()
        old,opening=self.closes.get(route,(None,10**11))
        balance=opening
        entries=[]
        def add(kind,amount,refs=(),reverses=None,details=None):
            nonlocal balance
            key=f"{reference}/{len(entries)+1}"
            balance-=amount
            value_date=booked
            if kind=="payment" and len(entries)%2==0:
                value_date=(date.fromisoformat(booked)+timedelta(days=2)).isoformat()
            if kind=="charge" and route in self.value_desk.last:
                value_date=self.value_desk.last[route]["request"]["from"]
            entries.append({"entry":key,"kind":kind,"amount":amount,"booked":booked,"value_date":value_date,
                            "references":list(refs),"reverses":reverses,"balance":balance})
            if details is not None:entries[-1]["transfer_amounts"]=dict(details)
            return key
        earlier=self.previous_transfers.pop(route,None)
        if earlier is not None:
            old_entry,owner_ref,portion,bank_alias=earlier
            aliases={**aliases,owner_ref:bank_alias}
            sign=1 if portion>0 else -1
            for part in (sign*(abs(portion)//4),sign*(abs(portion)//3)):
                add("return",-part,[owner_ref],old_entry,{owner_ref:-part})
                add("payment",part,[owner_ref],details={owner_ref:part})
        first,amount=items[0]
        rest=items[1:]
        companion=next(((ref,value) for ref,value in rest if abs(value)>=3 and
                        (value>0)==(amount>0)),None)
        if idx>=9 and abs(amount)>=3 and companion is not None:
            pair=[(first,amount),companion]
            instalment={ref:(1 if value>0 else -1)*(abs(value)//3) for ref,value in pair}
            remaining={ref:value-instalment[ref] for ref,value in pair}
            first_entry=add("payment",sum(instalment.values()),list(instalment),details=instalment)
            add("payment",sum(remaining.values()),list(remaining),details=remaining)
            if abs(instalment[first])>=8:
                self.previous_transfers[route]=(first_entry,first,instalment[first],aliases[first])
            rest=[item for item in rest if item!=companion]
        elif abs(amount)>=2:
            part=amount//2
            add("payment",part,[first])
            transferred=add("payment",amount-part,[first])
            if idx%3==0:
                add("return",part-amount,reverses=transferred)
                add("payment",amount-part,[first])
        else:
            add("payment",amount,[first])
        # Older remittances on the same account can still be presented without detailed amounts.
        for positive in (True,False):
            group=[(k,v) for k,v in rest if (v>0)==positive]
            if group:add("payment",sum(v for _,v in group),[k for k,_ in group])
        add("charge",7+idx%5)
        data={"number":reference,"route":route,"currency":"EUR","from":booked,"through":booked,"previous":old,
              "opening":opening,"closing":balance,"lines":entries}
        edition="02" if idx<9 else "08"
        transmitted={"xml":bank_message(data,edition,aliases),"previous":{reference:old}}
        tape=None
        if idx<6:
            prior_receipt,tape=import_original(line,data,aliases,idx+1)
        page_record=None
        if idx in (6,8,10,14,16) and len(entries)>=3:
            result,page_record=deliver_pages(line,data,edition,aliases,[1,len(entries)-1])
            if result["statement"]["statement"]!=reference:raise ValueError("page file belongs to another close")
        accepted=line.request("ledger","bank-message",transmitted)
        if tape and prior_receipt["statements"]!=accepted["statements"]:
            raise ValueError("XML migration changed the accepted original bank activity")
        if accepted!=line.request("ledger","bank-message",transmitted):raise ValueError("cash file replay changed")
        normalized=line.request("ledger","bank-statement",data)
        if accepted["statements"]!=[normalized]:raise ValueError("bank import changed financial terms")
        allocation=line.request("ledger","match-bank-lines",{"statement":reference})
        if allocation["unresolved"]:raise ValueError("correspondent transfer could not be identified")
        decisions={r["entry"]:r for r in allocation["decisions"]}
        detailed=[]
        for entry in entries:
            if "transfer_amounts" not in entry:continue
            booked=decisions[entry["entry"]]
            legs={r["reference"]:r["amount"] for r in booked["allocations"]}
            if booked["authority"]!="bank-file" or legs!=entry["transfer_amounts"]:
                raise ValueError("cash split differs from the original transfer advice")
            detailed.append({"entry":entry["entry"],"paid":legs,"original_entry":entry["reverses"],
                             "decision":booked["decision_id"]})
        closed=line.request("ledger","close-bank-period",{"statement":reference})
        if closed["opening"]!=opening or closed["closing"]!=balance or closed["open_items"]:
            raise ValueError("cash settlement does not clear the open remittance register")
        sample=line.request("ledger","payment-trace",{"reference":first})
        if sample["outstanding"]!=0 or sum(v["amount"] for v in sample["entries"])!=amount:
            raise ValueError("split bank amounts did not clear their original remittance")
        self.closes[route]=(reference,balance)
        self.previous_proofs[reference]=closed["proof"]
        return {**closed,"transfer_details":detailed,"original_activity":tape,"page_file":page_record,"value_position":self.value_desk.accept(line,data)}
