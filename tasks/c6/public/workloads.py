"""Fixed Zipf rank sampler for gateway read traffic."""
import bisect
from itertools import accumulate

class ZipfKeys:
    def __init__(self, capacity=4096, exponent=1.15):
        self.keys=[]
        self.known=set()
        self.capacity=capacity
        self.weights=list(accumulate((rank+1)**(-exponent) for rank in range(capacity)))
    def observe(self,key):
        if len(self.keys)<self.capacity and key not in self.known:
            self.known.add(key)
            self.keys.append(key)
    def sample(self,rng):
        return self.keys[bisect.bisect_right(self.weights,rng.random()*self.weights[len(self.keys)-1],hi=len(self.keys))]


def batches(mib, mixed=True):
    """Each regional dispatch carries exactly one MiB of logical values."""
    for dispatch in range(mib):
        size=128 if mixed and dispatch%2==0 else 1024
        for batch in range((1<<20)//(64*size)):
            yield size,batch==0,dispatch
