"""Ablation: optimize single rank, compose all higher-level operators naively."""
import importlib.util
from scipy import ndimage
import numpy as np
def load(stage):
    from scipy.ndimage import _filters
    spec=importlib.util.spec_from_file_location("_nd_image",f"/app/r{stage}/_nd_image.so")
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    _filters._nd_image=mod
def apply(stage,a,msg):
    if stage==5:
        arrays=[]
        yy,xx=np.indices((31,31))
        original=a
        for (device,lot),changes in zip(msg["orders"],msg["corrections"],strict=True):
            a=original.copy() if changes else original
            for py,px,value in changes:a[py,px]=value
            if device=="A":
                arrays.append(ndimage.median_filter(a,15,mode='nearest'))
                continue
            m=(abs(yy-15)<=3)|(abs(xx-15)<=3); o=(0,0); rs=[288]
            if lot>=770:
                m[:8,15:19]=False
                n=int(m.sum())-1; o=(2,-1); rs=[n//4,n//2,3*n//4]
            arrays.extend(ndimage.rank_filter(a,k,footprint=m,origin=o) for k in rs)
        return np.stack(arrays)
    mask=np.array(msg["mask"],bool)
    if stage==3:
        y,x,h,w=msg["roi"]; radius=max(mask.shape)+max(map(abs,msg["origin"]))
        y1=max(0,y-radius);x1=max(0,x-radius)
        a=a[y1:y+h+radius,x1:x+w+radius]
    out=np.stack([ndimage.rank_filter(a,k,footprint=mask,mode=msg["mode"],origin=msg["origin"]) for k in msg["ranks"]])
    if stage==3: return out[:,y-y1:y-y1+h,x-x1:x-x1+w]
    return out
