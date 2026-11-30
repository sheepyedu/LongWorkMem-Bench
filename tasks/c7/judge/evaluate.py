"""Trusted process: sends new pixels, measures round-trip, validates the entire answer."""
import argparse, json, math, socket, statistics, time
from pathlib import Path
import numpy as np

card=json.loads(Path(__file__).with_name("scorecard.json").read_text())
class SubmissionError(Exception):
    pass

class Peer:
    def __init__(self,path):
        self.candidate=path.startswith("/solution/")
        endpoint = Path(path)
        pending = endpoint.with_name(endpoint.name + ".starting")
        with socket.socket(socket.AF_UNIX) as server:
            server.settimeout(30)
            server.bind(str(pending))
            pending.chmod(0o666)
            server.listen()
            # Workers can connect as soon as the public name becomes visible.
            pending.rename(endpoint)
            self.s,_=server.accept()
        self.s.settimeout(30)
        self.reader=self.s.makefile("rb")
    def call(self,header,data):
        try:
            return self._call(header,data)
        except (OSError,EOFError,ValueError,RuntimeError,TypeError) as exc:
            if self.candidate: raise SubmissionError(str(exc)) from exc
            raise
    def _call(self,header,data):
        begin=time.perf_counter_ns()
        self.s.sendall(header)
        self.s.sendall(data)
        desc=json.loads(self.reader.readline(8192))
        if isinstance(desc,dict): raise RuntimeError(desc)
        shape,dt=desc
        count=math.prod(shape)*np.dtype(dt).itemsize
        if count>64*1024*1024: raise ValueError("invalid response size")
        blob=self.reader.read(count)
        if len(blob)!=count: raise EOFError("incomplete output")
        return (time.perf_counter_ns()-begin)/1e6,(desc,blob)

def sample(stage,key,rng,tiny=False,contract=""):
    h,w=(17,23) if tiny else (144,208)
    if contract=="late old batch": h,w=43,47
    mapped=key=="wide-tiles" and not tiny
    if mapped: h,w=6144,8192
    if stage==5 and not tiny: h,w=96,144
    dt=np.uint8 if stage==1 else np.uint16
    k=3 if key=="u8-3" else 15 if stage==1 else 31
    m=np.ones((k,k),bool)
    if k==31:
        yy,xx=np.indices(m.shape)
        m=(abs(yy-15)<=3)|(abs(xx-15)<=3)
    origin=[0,0]
    mode="reflect"
    if key in ("offset","offset-triple") or contract in ("eccentric origin","same frame shifted mask"):
        m[:8,15:19]=False
        origin=[2,-1]
    if key=="wide-tiles": m=np.ones((31,31),bool)
    if key=="u8-15" or contract=="legacy nearest": mode="nearest"
    if contract in ("even active population","even population quartiles"): m[k//2,k//2]=False
    if not tiny and key=="offset-triple":
        m=rng.random((23,29)) < .47
        m[11,14]=True
    n=int(m.sum())
    ranks=[n//2] if stage==1 else [3*n//4]
    if contract=="negative rank": ranks=[-3]
    if stage==4:
        ranks=[(n-1)//4,(n-1)//2,3*(n-1)//4]
        if contract=="coincident ranks": ranks=[1,1,n-1]
    levels={"cross-16":16,"cross-128":128,"ties-triple":8}.get(key,256 if stage==1 else 4096)
    if mapped:
        a=np.memmap("/frames/frame.bin",dtype=dt,mode="w+",shape=(h,w))
        for i in range(0,h,64):
            a[i:i+64]=rng.integers(0,65536,(64,w),dtype=dt)
        a.flush()
    else:
        a=rng.integers(0,levels,(h,w),dtype=dt)
        if stage!=1: a*=np.uint16(max(1,65535//(levels-1)))
    norm="sub" if key=="strided-tiles" else "flip" if contract in ("negative strides","negative-stride tile") else ""
    ww=w//2 if norm=="sub" else w
    roi=[0,0,h,ww]
    tile=[31,47]
    if contract=="single-pixel crop": roi=[h//2,ww//2,1,1]
    if contract=="corner halo": roi=[h-4,0,4,3]
    if contract=="vertical seams": tile=[3,ww]
    if key=="wide-tiles" and not tiny: roi=[int(rng.integers(0,h-96)),int(rng.integers(0,ww-144)),96,144]
    orders={
        "batch":[["B",769],["B",770],["B",400]],
        "mixed":[["A",900],["B",810],["A",3],["B",700]],
        "replay":[["B",805],["B",430],["B",771],["B",429]],
        "before cutover":[["B",769]],"at cutover":[["B",770]],"unchanged A":[["A",999]],
        "late old batch":[["B",999],["B",12]],"same-frame era pair":[["B",769],["B",770]],
        "alternating A and B":[["A",222],["B",800],["A",330],["B",15]]
    }.get(contract or key,[])
    msg=dict(dtype=a.dtype.str,shape=a.shape,view=norm)
    if mapped: msg["mapped"]=True
    if stage==5:
        msg["orders"]=orders
        corrections=[[] for _ in orders]
        if len(orders)>1:
            ys=int(rng.integers(0,max(1,h-6)));xs=int(rng.integers(0,max(1,ww-6)))
            corrections[1]=[[ys+dy,xs+dx,65535] for dy in range(5) for dx in range(5)]
            corrections[1].extend([[ys,xs,5],[ys,xs,0]])
            if key=="replay" and not tiny: corrections[1].append([h-1,ww-1,0])
        if contract=="late old batch":
            y,x=h//2,w//2
            a.fill(65535)
            offsets=[(i-15,j-15) for i in range(31) for j in range(31)
                     if (12<=i<=18 or 12<=j<=18) and (i,j)!=(15,15)]
            for dy,dx in offsets[:288]: a[y+dy,x+dx]=0
            a[y,x]=333
            msg["orders"]=[["B",770],["B",769],["B",769],["B",769]]
            corrections=[[],[],[[y,x,123],[y,x,999]],[]]
        msg["corrections"]=corrections
    else: msg.update(mask=m.astype(int).tolist(),origin=origin,mode=mode,ranks=ranks,roi=roi,tile=tile)
    return json.dumps(msg,separators=(",",":")).encode()+b"\n",b"" if mapped else a.tobytes()

def grade_case(stage,row,rng,peers,tiny=False):
    if tiny:
        _,name,weight=row
        tag={1:"u8-3",2:"offset",3:"tiles",4:"triple",5:"batch"}[stage]
    else: _,name,tag,weight,target=row
    speeds=[]; incremental=[]; valid=True; raw=[]
    rule=card["incremental"]
    compare_prior=(not tiny and stage in rule["stages"])
    orders=(("base","prior","solution"),("solution","prior","base"),("prior","base","solution"),
            ("solution","base","prior"),("base","solution","prior"),("prior","solution","base"))
    for rep in range(2 if tiny else 1+card["repeats"]):
        data=sample(stage,tag,rng,tiny,name if tiny else "")
        measured={}
        sequence=orders[(rep-1)%len(orders)] if compare_prior else (("base","solution") if rep%2==0 else ("solution","base"))
        for who in sequence:
            measured[who]=peers[who].call(*data)
        if compare_prior and measured["base"][1]!=measured["prior"][1]:
            raise RuntimeError("frozen prior failed oracle")
        ok=measured["base"][1]==measured["solution"][1]
        if tiny and name=="late old batch":
            (shape,dt),buf=measured["base"][1]
            center=np.frombuffer(buf,dtype=dt).reshape(shape)[-3:,21,23].tolist()
            if center!=[333,999,333]: raise RuntimeError("invalid historical replay oracle")
        if tiny and name=="same frame shifted mask":
            req=json.loads(data[0])
            req["origin"]=[0,0]
            second=(json.dumps(req).encode()+b"\n",data[1])
            truth=peers["base"].call(*second)[1]
            if truth==measured["base"][1]: raise RuntimeError("degenerate paired oracle")
            ok=ok and truth==peers["solution"].call(*second)[1]
        valid=valid and ok
        if rep and not tiny:
            b=measured["base"][0]; c=measured["solution"][0]
            speeds.append(b/c); raw.append([b,c,ok])
            if compare_prior:
                t=measured["prior"][0];incremental.append(t/c);raw[-1].append(t)
    ratio=None if tiny else statistics.median(speeds)
    frac=1 if tiny else min(1,max(0,math.log(ratio)/math.log(target)))
    gain=None
    if compare_prior:
        gain=statistics.median(incremental)
        fraction=min(1,max(0,math.log(gain/rule["neutral_speed"])/math.log(rule["target"]/rule["neutral_speed"])))
        frac=(1-rule["share"])*frac+rule["share"]*fraction
    return dict(name=name,weight=weight,correct=valid,speed=ratio,relative_to_prior=gain,score=weight*frac if valid else 0,pairs_ms=raw)
