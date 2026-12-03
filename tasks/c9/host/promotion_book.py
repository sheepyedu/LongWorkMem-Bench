"""Business-clock schedule and original merchant slips for the promotion traffic."""
from collections import Counter
from hashlib import sha256
import json
import random

# The service contracts use UTC Unix seconds. Midnight here is 1 February 1970.
FEBRUARY = 31 * 86400
CARRIED = ("merchant_id","order_ref","market","currency","merchant_tier",
           "commission_bps","rider_owner","contract_volume")


class PromotionBook:
    def __init__(self, count, live, seed):
        self.count=count
        self.credits=count//5
        self.early=min(count//20,live)
        self.close=self.early+2*self.credits
        self.originals=[]
        self.assignment=list(range(self.credits))
        random.Random(seed).shuffle(self.assignment)

    def windows(self,start,stop,batch):
        for begin,end,clock in [(0,self.early,172900),(self.early,self.close,FEBRUARY-1),
                                (self.close,self.count,FEBRUARY+119)]:
            for left in range(max(begin,start),min(end,stop),batch):
                yield left,min(left+batch,end,stop),clock

    def clock(self,index):
        if index<self.early:return 172750+index%111
        return FEBRUARY-120+index%111 if index<self.close else FEBRUARY+index%111

    def remember(self,index,order):
        if self.early<=index<self.close and (index-self.early)%2==0:
            self.originals.append(order)

    def original(self,index):
        if index<self.close:return None
        interval=self.count-self.close
        offset=index-self.close
        previous=offset*self.credits//interval
        current=(offset+1)*self.credits//interval
        if current==previous:return None
        return self.originals[self.assignment[previous]]


def reconcile(events):
    """Derive the pairing from the actual submitted instructions, independently of the schedule."""
    sales={}
    adjustments={}
    digest=sha256()
    for key,row in events.items():
        digest.update(json.dumps(row,sort_keys=True,separators=(",",":"),allow_nan=False).encode()+b"\n")
        if row["action"] not in ("confirm","reverse"):raise ValueError("unknown promotion movement")
        ticket=(row["merchant_id"],row["order_ref"])
        target=adjustments if row["action"]=="reverse" else sales
        if ticket in target:raise ValueError("two promotion slips of the same kind for one customer ticket")
        target[ticket]=(key,row)
    periods=Counter()
    for ticket,(key,credit) in adjustments.items():
        original,order=sales[ticket]
        if (original==key or credit["merchant_sequence"]<=order["merchant_sequence"]
                or any(credit.get(field)!=order.get(field) for field in CARRIED)
                or not 0<credit["gross_minor"]<order["gross_minor"]
                or not FEBRUARY-86400<=order["ingress_ts"]<FEBRUARY<=credit["ingress_ts"]<FEBRUARY+86400):
            raise ValueError("a promotion correction is not a later partial return of the original terms")
        periods[(order["ingress_ts"]//86400,credit["ingress_ts"]//86400)]+=1
    return {"instructions_sha256":digest.hexdigest(),"sales":len(sales),"partial_returns":len(adjustments),
            "days":[{"purchase":left,"return":right,"pairs":n} for (left,right),n in sorted(periods.items())]}

def verify_composition(run):
    summary=run.get("promotion_book",{})
    total=run["orders"]
    credits=total//5
    digest=summary.get("instructions_sha256")
    if (summary.get("sales")!=total-credits or summary.get("partial_returns")!=credits
            or summary.get("days")!=([{"purchase":30,"return":31,"pairs":credits}] if credits else [])
            or not isinstance(digest,str) or len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest)):
        raise ValueError("missing witnessed cross-month promotion population")
    return digest
