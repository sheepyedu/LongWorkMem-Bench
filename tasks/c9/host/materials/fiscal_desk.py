"""Independent cash-office calendar cards and their settlement journal cross-check."""
from datetime import date, timedelta

# These are the year ends printed on the two office cards. Walk the weekly
# cards directly; the service calculates its calendar from the charter rule.
ENDS={
    "Continental/19":("2021-05-29","2022-05-28","2023-05-27","2024-05-25","2025-05-31","2026-05-30","2027-05-29"),
    "Atlantic/07":("2021-11-26","2022-11-25","2023-11-24","2024-11-22","2025-11-28","2026-11-27","2027-11-26"),
}
PATTERNS={"Continental/19":((4,4,5),12),"Atlantic/07":((4,5,4),11)}
EPOCH=date(1970,1,1)


def windows(charter, when):
    annual=[date.fromisoformat(v) for v in ENDS[charter]]
    pattern,extra=PATTERNS[charter]
    cards=[]
    for first,final in zip(annual,annual[1:]):
        cursor=first+timedelta(days=1)
        for number in range(1,13):
            weeks=pattern[(number-1)%3]+int((final-first).days==371 and extra==number)
            last=cursor+timedelta(days=7*weeks-1)
            cards.append((cursor,last,number,final.year,weeks))
            cursor=last+timedelta(days=1)
        if cursor!=final+timedelta(days=1):raise ValueError("published year cards disagree")
    i=next(i for i,r in enumerate(cards) if r[0]<=when<=r[1])
    current=cards[i];old=cards[i-12];last=cards[i-1]
    elapsed=when-current[0]
    comparable=min(old[1],old[0]+elapsed)
    return current,{"period_to_date":(current[0],when),"previous_period_at_same_day":(last[0],min(last[1],last[0]+elapsed)),
                    "previous_year_at_same_day":(old[0],comparable),"year_to_date":(cards[i-current[2]+1][0],when),
                    "comparable_year_to_date":(cards[i-12-current[2]+1][0],comparable)}


def classify(rows, first, close, field):
    eligible=[r for r in rows if first<=EPOCH+timedelta(days=r[field]//86400)<=close]
    gross=sum(r["gross_atoms"] for r in eligible);fee=sum(r["fee_atoms"] for r in eligible)
    return {"gross":gross,"fees":fee,"net":gross-fee,"count":len(eligible)}


def report_totals(population, scope, charter, when):
    rows=[r for r in population if r["cohort"]==scope]
    card,periods=windows(charter,when)
    totals={}
    for label,(first,last) in periods.items():
        accrued=classify(rows,first,last,"effective_at")
        posted=classify(rows,first,last,"posted_at")
        totals[label]={"from":first.isoformat(),"through":last.isoformat(),"days":(last-first).days+1,
                       "effective":accrued,"posted":posted,
                       "posted_less_effective":{k:posted[k]-v for k,v in accrued.items()}}
    return card,totals


class FiscalOffice:
    def __init__(self):
        self.journal=[]
        self.last={}

    def close(self,line,period,day,account,journals):
        self.journal.extend(journals)
        output=[]
        for charter in ENDS:
            when=date.fromisoformat(day)
            request={"statement":period+"/"+charter+"/"+account,"account":account,"charter":charter,"as_of_day":day}
            receipt=line.request("report","fiscal-close",request)
            card,totals=report_totals(self.journal,account,charter,when)
            if (receipt["windows"]!=totals or (receipt["period"],receipt["year"],receipt["period_weeks"])!=card[2:]):
                raise ValueError("reported fiscal earnings differ from the original weekly cards and signed ledger")
            previous=self.last.get((account,charter))
            if previous:
                earlier_req,earlier=previous
                if line.request("report","fiscal-close",earlier_req)!=earlier:
                    raise ValueError("later publication changed a previously filed fiscal close")
                change=line.request("report","fiscal-restatement",{"statement":earlier_req["statement"]})
                _,latest=report_totals(self.journal,account,charter,date.fromisoformat(earlier_req["as_of_day"]))
                expected={k:{axis:{col:v-earlier["windows"][k][axis][col] for col,v in cell[axis].items()}
                             for axis in ("effective","posted","posted_less_effective")} for k,cell in latest.items()}
                if change["original"]!=earlier["seal"] or change["changes"]!=expected:
                    raise ValueError("original fiscal report lost its publication horizon")
            self.last[account,charter]=(request,receipt)
            point=totals["period_to_date"]
            output.append((account,charter,receipt["year"],receipt["period"],receipt["period_weeks"],
                           point["effective"]["count"],point["effective"]["net"],point["posted"]["net"],
                           totals["previous_year_at_same_day"]["effective"]["net"]))
        return output
