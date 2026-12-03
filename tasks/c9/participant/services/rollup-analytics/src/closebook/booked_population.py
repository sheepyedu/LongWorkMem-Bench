from bisect import bisect_right
from collections import defaultdict
from datetime import date
from hashlib import sha256
import json
from .measures import Measures
from .charter_registry import packed


class PrefixBook:
    def __init__(self,groups):
        self.days=sorted(groups)
        self.accumulated=[Measures()]
        for mark in self.days:
            self.accumulated.append(self.accumulated[-1]+groups[mark])

    def balance(self, first, through):
        day0=date(1970,1,1).toordinal()
        lo=bisect_right(self.days,first.toordinal()-day0-1)
        hi=bisect_right(self.days,through.toordinal()-day0)
        return self.accumulated[hi]-self.accumulated[lo]


def population(db,scope,cut):
    effective=defaultdict(Measures)
    posted=defaultdict(Measures)
    evidence=sha256()
    included=0
    regions=set(scope["markets"])
    rows=db.execute("""SELECT f.filing,f.source_position,i.entry FROM publication_filing f
        JOIN inbox i ON i.position=f.source_position
        WHERE f.filing<=? AND json_extract(i.entry,'$.cohort')=? ORDER BY f.filing""",(cut,scope["account"]))
    for row in rows:
        event=json.loads(row["entry"])
        if regions and event["region"] not in regions:
            continue
        if type(event["effective_at"]) is not int or type(event["posted_at"]) is not int:
            raise ValueError("the publication does not identify both commercial clocks")
        values=Measures(event["gross_atoms"],event["fee_atoms"],1)
        effective[event["effective_at"]//86400]+=values
        posted[event["posted_at"]//86400]+=values
        proof=[row["filing"],row["source_position"],event["journal_ref"],event["region"],
               event["effective_at"],event["posted_at"],values.principal,values.commission]
        evidence.update(packed(proof).encode()+b"\n")
        included+=1
    return PrefixBook(effective),PrefixBook(posted),evidence.hexdigest(),included
