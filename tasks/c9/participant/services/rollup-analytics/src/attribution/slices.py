from collections import defaultdict
from dataclasses import dataclass
from closebook.measures import Measures
from hashlib import sha256
import json


@dataclass(frozen=True, order=True)
class Bucket:
    day: int
    market: str
    basis: str

    @classmethod
    def from_posting(cls, posting):
        return cls(posting["effective_at"]//86400,posting["region"],posting.get("authority","unrecorded"))


class Breakdown:
    def __init__(self):
        self.buckets = defaultdict(Measures)
        self.span = {}
        self.original = sha256()
        self.total = Measures()

    def add(self, posting):
        bucket = Bucket.from_posting(posting)
        delta = Measures(posting["gross_atoms"],posting["fee_atoms"],1)
        self.total += delta
        self.buckets[bucket] += delta
        sequence = posting["position"]
        if bucket in self.span:
            self.span[bucket][1] = sequence
        else:
            self.span[bucket] = [sequence,sequence]
        proof = [sequence,posting["journal_ref"],bucket.day,bucket.market,bucket.basis,
                 delta.principal,delta.commission]
        self.original.update(json.dumps(proof,separators=(",",":"),ensure_ascii=False).encode()+b"\n")

    def rows(self):
        for b,amount in sorted(self.buckets.items()):
            yield {"day":b.day,"market":b.market,"basis":b.basis,**amount.as_dict(),
                   "first_posting":self.span[b][0],"last_posting":self.span[b][1]}

    def summary(self):
        return {"totals":self.total.as_dict(),"buckets":len(self.buckets),"journal_proof":self.original.hexdigest()}
