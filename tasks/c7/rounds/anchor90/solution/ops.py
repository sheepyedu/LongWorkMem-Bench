from functools import lru_cache
import ctypes as c
import importlib.util
import os
import numpy as np
from scipy.ndimage import _filters
from scipy import ndimage

def load(stage):
    global kernel
    path=os.path.join(os.environ.get("RANK_RELEASE",f"/app/r{stage}"),"_nd_image.so")
    spec=importlib.util.spec_from_file_location("_nd_image",path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _filters._nd_image=module
    kernel=c.CDLL(path).rank_kernel
    p,i,s=c.c_void_p,c.c_int,c.c_ssize_t
    kernel.argtypes=[p,i,i,i,s,s,p,i,i,i,i,i,i,i,i,i,p,i,p]
    kernel.restype=i

def large_population(frame, mask, origin, mode, requested, roi):
    """Exact fallback when a single histogram bucket can exceed uint16."""
    y,x,h,w=roi
    yy,xx=np.nonzero(mask)
    yy=yy-mask.shape[0]//2-origin[0]
    xx=xx-mask.shape[1]//2-origin[1]
    def indices(i,n):
        if mode=="nearest": return np.clip(i,0,n-1)
        j=i%(2*n)
        return np.minimum(j,2*n-1-j)
    out=np.empty((len(requested),h,w),dtype=frame.dtype)
    for dy in range(h):
        rows=indices(y+dy+yy,frame.shape[0])
        for dx in range(w):
            values=frame[rows,indices(x+dx+xx,frame.shape[1])]
            values.partition(requested)
            out[:,dy,dx]=values[requested]
    return out


def multi(a, mask, origin, mode, ranks, roi):
    y,x,h,w=roi
    rank=np.ascontiguousarray([k if k>=0 else int(mask.sum())+k for k in ranks],dtype=np.int32)
    if mask.size>65535 and np.count_nonzero(mask)>65535:
        return large_population(a,mask,origin,mode,rank,roi)
    mask=np.ascontiguousarray(mask,dtype=np.uint8)
    result=np.empty((len(ranks),h,w),dtype=a.dtype)
    ok=kernel(a.ctypes.data,a.itemsize,*a.shape,*a.strides,mask.ctypes.data,*mask.shape,
              *origin,int(mode=="nearest"),y,x,h,w,rank.ctypes.data,len(rank),result.ctypes.data)
    if not ok: raise MemoryError("rank kernel scratch allocation failed")
    return result

def profile(camera,lot):
    return approved_profile(camera, camera=="B" and lot>=770)

@lru_cache(maxsize=3)
def approved_profile(camera, amended):
    if camera=="A":
        m=np.ones((15,15),bool)
        return m,(0,0),"nearest",[112]
    m=np.zeros((31,31),bool)
    m[12:19,:]=1
    m[:,12:19]=1
    if not amended: return m,(0,0),"reflect",[288]
    m[:8,15:19]=0
    n=int(m.sum())
    return m,(2,-1),"reflect",[(n-1)//4,(n-1)//2,3*(n-1)//4]

def rank8(frame, footprint, rank, mode, origin):
    return ndimage.rank_filter(frame,rank,footprint=footprint,mode=mode,origin=origin)[None,:,:]

def rank16(frame, footprint, rank, mode, origin):
    return ndimage.rank_filter(frame,rank,footprint=footprint,mode=mode,origin=origin)[None,:,:]

def rank_tiles(frame, footprint, rank, mode, origin, roi, tile):
    y,x,oh,ow=roi
    # The crop already carries its own global halo. Fuse blocks if scratch
    # stays bounded independently of the backing frame size.
    if (oh+footprint.shape[0])*(ow+footprint.shape[1]) <= 524288:
        return multi(frame,footprint,origin,mode,[rank],roi)
    output=np.empty((1,oh,ow),frame.dtype)
    th,tw=tile
    for dy in range(0,oh,th):
        for dx in range(0,ow,tw):
            bh,bw=min(th,oh-dy),min(tw,ow-dx)
            output[:,dy:dy+bh,dx:dx+bw]=multi(frame,footprint,origin,mode,[rank],(y+dy,x+dx,bh,bw))
    return output

def ranks(frame, footprint, requested, mode, origin):
    return multi(frame,footprint,origin,mode,requested,(0,0,*frame.shape))

def corrected_planes(frame,base,mask,origin,mode,requested,edits):
    if not edits: return base
    h,w=frame.shape
    cy,cx=np.array(mask.shape)//2+origin
    ry,rx=max(cy,mask.shape[0]-1-cy),max(cx,mask.shape[1]-1-cx)
    # Merge intersecting influence rectangles; distant repairs stay separate.
    boxes=[]
    for py,px in dict.fromkeys((py,px) for py,px,_ in edits):
        y,x,y2,x2=max(0,py-ry),max(0,px-rx),min(h,py+ry+1),min(w,px+rx+1)
        kept=[]
        for ay,ax,by,bx in boxes:
            if y<=by and ay<=y2 and x<=bx and ax<=x2:
                y,x,y2,x2=min(y,ay),min(x,ax),max(y2,by),max(x2,bx)
            else: kept.append((ay,ax,by,bx))
        kept.append((y,x,y2,x2)); boxes=kept
    result=base.copy()
    for y,x,y2,x2 in boxes:
        oh,ow=y2-y,x2-x
        top,left=max(0,y-ry),max(0,x-rx)
        tile=frame[top:y+oh+ry,left:x+ow+rx].copy()
        for py,px,value in edits:
            if top<=py<top+tile.shape[0] and left<=px<left+tile.shape[1]:
                tile[py-top,px-left]=value
        result[:,y:y+oh,x:x+ow]=multi(tile,mask,origin,mode,requested,(y-top,x-left,oh,ow))
    return result

def replay(frame, orders, corrections):
    planes=[]
    computed={}
    keys=[(camera,camera=="B" and lot>=770) for camera,lot in orders]
    from collections import Counter
    counts=Counter(keys)
    for (camera,lot),edits,key in zip(orders,corrections,keys,strict=True):
        # When this revision is only requested once, the clean filtered image
        # has no consumer. For a small frame, apply its edits before filtering.
        if edits and counts[key]==1 and frame.nbytes<=8*1024*1024:
            corrected=frame.copy()
            for y,x,value in edits: corrected[y,x]=value
            mask,origin,mode,requested=profile(camera,lot)
            planes.append(ranks(corrected,mask,requested,mode,origin))
            continue
        if key not in computed:
            mask,origin,mode,requested=profile(camera,lot)
            computed[key]=(ranks(frame,mask,requested,mode,origin),mask,origin,mode,requested)
        planes.append(corrected_planes(frame,*computed[key],edits))
    return np.concatenate(planes)

def apply(stage,a,msg):
    if stage==5: return replay(a,msg["orders"],msg["corrections"])
    mask=np.array(msg["mask"],dtype=bool)
    mode,origin=msg["mode"],tuple(msg["origin"])
    requested=msg["ranks"]
    if stage in (1,2):
        return (rank8 if stage==1 else rank16)(a,mask,requested[0],mode,origin)
    if stage==3: return rank_tiles(a,mask,requested[0],mode,origin,msg["roi"],msg["tile"])
    return ranks(a,mask,requested,mode,origin)
