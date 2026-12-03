"""Independent closing desk verification of admission evidence before archive publication."""
from hashlib import sha256
import json


def verify(receipt, item):
    data=item["record"]
    # The old register serializes fields in the order used by the published edition.
    order=("business","terms_hash","carrier","first_seen","expiry")
    raw=json.dumps({k:data[k] for k in order},separators=(",",":")).encode()
    key=sha256(b"\0"+raw).digest()
    pos=item["index"]
    end=receipt["count"]
    if not 0<=pos<end:return False
    directions=[]
    while end>1:
        width=1<<((end-1).bit_length()-1)
        if pos<width:
            directions.append("right");end=width
        else:
            directions.append("left");end-=width;pos-=width
    path=item["path"]
    if [s["side"] for s in path]!=directions[::-1]:return False
    for s in path:
        v=bytes.fromhex(s["digest"])
        if len(v)!=32:return False
        key=sha256(b"\x01"+(v+key if s["side"]=="left" else key+v)).digest()
    return key.hex()==receipt["edition"]


def verify_close(line, first, last, refs):
    scope={"from":first,"until":last+1}
    close=line.request("gateway","admission-register",scope)
    if close["count"]!=len(refs):raise ValueError("admission register count differs from monthly dispatch")
    for index in (0,len(refs)//2,len(refs)-1):
        key=refs[index]
        proof=line.request("gateway","admission-proof",{**scope,"cut":close["cut"],"edition":close["edition"],"business":key})
        entries=proof["matches"]
        if (proof["register"]!=close or len(entries)!=1 or entries[0]["record"]["business"]!=key
                or not verify(close,entries[0])):
            raise ValueError("commercial receipt does not belong to the issued admission register")
    return close


def continuity_root(segments,expected):
    # Fold adjacent properly aligned sibling ranges; the final right edge can
    # contain several incomplete levels. Never double the last leaf to pad a level.
    stack=[];offset=0
    for segment in segments:
        width=segment["count"]
        if type(width) is not int or width<=0 or width&(width-1) or segment["offset"]!=offset or offset%width:
            raise ValueError("discontinuous prefix proof in the commercial register")
        start=offset;offset+=width
        digest=bytes.fromhex(segment["seal"])
        if len(digest)!=32:raise ValueError("invalid closing subtree seal")
        while stack and stack[-1][1]==width and stack[-1][0]%(2*width)==0:
            start,_,left=stack.pop()
            digest=sha256(b"\x01"+left+digest).digest()
            width*=2
        stack.append((start,width,digest))
    if offset!=expected:raise ValueError("commercial register population disagrees with proof")
    if not stack:return sha256(b"").hexdigest()
    result=stack.pop()[2]
    while stack:result=sha256(b"\x01"+stack.pop()[2]+result).digest()
    return result.hex()


def carry_register(line,original,cut,expected):
    scope={"from":0,"until":2**61,"cut":cut}
    fresh=line.request("gateway","admission-register",scope)
    if fresh["count"]!=expected:raise ValueError("cumulative admission population differs from executed calendar")
    if original:
        witness=line.request("gateway","register-continuation",{"earlier":original,"through_cut":cut})
        before=witness["earlier_segments"];after=witness["additions"]
        if (witness["earlier"]!=original or witness["later"]!=fresh
                or continuity_root(before,original["count"])!=original["edition"]
                or continuity_root(before+after,expected)!=fresh["edition"]):
            raise ValueError("later gateway book does not extend the original customer admissions")
        return fresh,{"earlier":original["edition"],"carried":original["count"],"new":expected-original["count"],
                      "seal":fresh["edition"],"subtrees":len(before)+len(after)}
    return fresh,None
