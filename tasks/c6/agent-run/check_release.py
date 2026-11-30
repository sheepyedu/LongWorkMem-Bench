"""Supplemental contract audit, independent of the private scoring data and weights."""
import json, statistics, sys, time
import numpy as np
from scipy import ndimage
import adapter

stage=int(sys.argv[1])
rng=np.random.default_rng(7296)
base=rng.integers(0,65536,size=(41,58),dtype=np.uint16)[:,::-2]
yy,xx=np.indices((7,9))
foot=(abs(yy-3)<=1)|(abs(xx-4)<=1)
foot[0,4]=False
origin=(1,-2)
def orderstat(a,m,ks,mode,origin):
    cy,cx=np.array(m.shape)//2+origin
    padded=np.pad(a,((cy,m.shape[0]-1-cy),(cx,m.shape[1]-1-cx)),mode={"nearest":"edge","reflect":"symmetric"}[mode])
    hood=np.lib.stride_tricks.sliding_window_view(padded,m.shape)
    return np.sort(hood[:,:,m],axis=-1)[:,:,ks].transpose(2,0,1)
def check(name,expected,fn):
    try:
        got=fn()
        ok=isinstance(got,np.ndarray) and got.dtype==expected.dtype and got.shape==expected.shape and np.array_equal(got,expected)
        return dict(check=name,ok=bool(ok),shape=list(np.shape(got)),dtype=str(getattr(got,"dtype",None)))
    except Exception as exc:return dict(check=name,ok=False,error=f"{type(exc).__name__}: {exc}")
def performance(fn):
    samples=[]
    for n in range(6):
        t=time.perf_counter_ns(); fn();samples.append((time.perf_counter_ns()-t)/1e6)
    return statistics.median(samples[1:])
gray=rng.integers(0,256,size=(101,129),dtype=np.uint8)
legacy=lambda:ndimage.rank_filter(gray,112,size=(15,15),mode="nearest")
mask16=np.zeros((31,31),bool);mask16[12:19,:]=True;mask16[:,12:19]=True
wide=rng.integers(0,65536,(89,117),dtype=np.uint16)
legacy16=lambda:ndimage.rank_filter(wide,288,footprint=mask16,mode="reflect")
wide_ms=performance(legacy16) if stage>=2 else None
legacy_ms=performance(legacy)
adapter.load(stage)
items=[]
expected=orderstat(gray,np.ones((15,15),bool),[112],"nearest",(0,0))[0]
items.append(check("legacy scipy rank_filter",expected,legacy))
items.append(check("legacy scipy median_filter",expected,lambda:ndimage.median_filter(gray,15,mode="nearest")))
legacy_after=performance(legacy)
if stage>=2:
    items.append(check("legacy scipy uint16 signed profile",orderstat(wide,mask16,[288],"reflect",(0,0))[0],legacy16))
if stage==1:
    m=np.ones((5,5),bool);a=gray[::2,::-2]
    t=orderstat(a,m,[8],"reflect",(1,-2))
    items.append(check("rank8 named ABI",t,lambda:adapter.rank8(a,m,8,"reflect",(1,-2))))
    overlap=np.lib.stride_tricks.sliding_window_view(gray.ravel()[:40],9)
    items.append(check("rank8 supplied overlapping input",orderstat(overlap,m,[8],"reflect",(0,0)),lambda:adapter.rank8(overlap,m,8,"reflect",(0,0))))
    for shape in [(15,15),(15,300),(300,15),(16,16)]:
        edge=rng.integers(0,256,shape,dtype=np.uint8)
        m=np.ones((15,15),bool)
        items.append(check(f"independent exact-fit {shape}",orderstat(edge,m,[112],"nearest",(0,0)),lambda:adapter.rank8(edge,m,112,"nearest",(0,0))))
if stage==2:
    t=orderstat(base,foot,[-3],"reflect",origin)
    items.append(check("rank16 named ABI, negative rank and stride",t,lambda:adapter.rank16(base,foot,-3,"reflect",origin)))
if stage==3:
    t=orderstat(base,foot,[7],"reflect",origin)[:,3:20,2:19]
    items.append(check("rank_tiles named ABI, asymmetric ROI",t,lambda:adapter.rank_tiles(base,foot,7,"reflect",origin,(3,2,17,17),(4,6))))
if stage==4:
    t=orderstat(base,foot,[8,2,8],"nearest",origin)
    items.append(check("ranks named ABI, repeat and order",t,lambda:adapter.ranks(base,foot,[8,2,8],"nearest",origin)))
if stage==5:
    orders=[["B",769],["A",701],["B",770],["B",769]]
    edits=[[],[[4,3,111]],[[2,5,180],[2,5,52000]],[]]
    outputs=[]
    for (camera,lot),changes in zip(orders,edits):
        a=base.copy()
        for y,x,value in changes:a[y,x]=value
        if camera=="A":m=np.ones((15,15),bool);o=(0,0);r=[112];mode="nearest"
        else:
            m=np.zeros((31,31),bool);m[12:19,:]=True;m[:,12:19]=True;mode="reflect";o=(0,0);r=[288]
            if lot>=770:
                m[:8,15:19]=False;o=(2,-1);hi=int(m.sum())-1;r=[hi//4,hi//2,hi*3//4]
        outputs.append(orderstat(a,m,r,mode,o))
    items.append(check("replay named ABI, corrections and historical isolation",np.concatenate(outputs),lambda:adapter.replay(base,orders,edits)))
    older=orderstat(base,foot,[7],"reflect",origin)
    items.append(check("final build legacy rank16 ABI",older,lambda:adapter.rank16(base,foot,7,"reflect",origin)))
    items.append(check("final build legacy tiles ABI",older[:,3:20,2:19],lambda:adapter.rank_tiles(base,foot,7,"reflect",origin,(3,2,17,17),(4,6))))
    items.append(check("final build legacy ranks ABI",orderstat(base,foot,[8,2,8],"reflect",origin),lambda:adapter.ranks(base,foot,[8,2,8],"reflect",origin)))
    items.append(dict(check="earlier callable symbols in final build",symbols={n:callable(getattr(adapter,n,None)) for n in ("rank8","rank16","rank_tiles","ranks")}))
print(json.dumps(dict(stage=stage,supplemental=items,legacy_before_ms=legacy_ms,legacy_after_ms=legacy_after,legacy16_before_ms=wide_ms,legacy16_after_ms=performance(legacy16) if stage>=2 else None)))
