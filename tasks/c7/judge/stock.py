"""Trusted frozen wheel; independent mask, revision and order-statistic logic."""
import numpy as np
from scipy import ndimage
def load(stage):
    import importlib.util
    from scipy.ndimage import _filters
    path="/app/baseline/_nd_image.so"
    spec=importlib.util.spec_from_file_location("_nd_image",path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _filters._nd_image=module
def apply(stage,frame,msg):
    def planes(mask,ranks,origin,mode):
        return np.stack([ndimage.rank_filter(frame,k,footprint=mask,mode=mode,origin=origin) for k in ranks])
    if stage==5:
        out=[]; cached={}
        yy,xx=np.indices((31,31))
        for (device,number),changes in zip(msg["orders"],msg["corrections"],strict=True):
            version=(device,device=="B" and number>=770)
            if version not in cached:
                if device=="A":
                    mask=np.ones((15,15),bool); rs=[112]; org=(0,0); mode="nearest"
                else:
                    mask=(abs(yy-15)<=3)|(abs(xx-15)<=3)
                    org=(0,0);mode="reflect";rs=[288]
                    if number>=770:
                        mask &= ~((yy<8)&(xx>=15)&(xx<=18))
                        hi=int(np.count_nonzero(mask))-1
                        org=(2,-1);rs=[hi//4,hi//2,hi*3//4]
                cached[version]=(planes(mask,rs,org,mode),mask,rs,org,mode)
            clean,mask,rs,org,mode=cached[version]
            if not changes: out.append(clean); continue
            patched=clean.copy()
            # Independent strategy: merge edits into a conservative bounding box.
            coords=np.array([p[:2] for p in changes])
            radius=np.maximum(np.array(mask.shape)//2+org,
                              np.array(mask.shape)-1-(np.array(mask.shape)//2+org))
            y,x=np.maximum(0,coords.min(0)-radius)
            y2,x2=np.minimum(frame.shape,coords.max(0)+radius+1)
            top,left=np.maximum(0,np.array([y,x])-radius)
            corner=np.minimum(frame.shape,np.array([y2,x2])+radius)
            local=frame[top:corner[0],left:corner[1]].copy()
            for py,px,value in changes:local[py-top,px-left]=value
            for i,k in enumerate(rs):
                filt=ndimage.rank_filter(local,k,footprint=mask,mode=mode,origin=org)
                patched[i,y:y2,x:x2]=filt[y-top:y2-top,x-left:x2-left]
            out.append(patched)
        return np.concatenate(out)
    if stage==3:
        y,x,h,w=msg["roi"]
        mask=np.array(msg["mask"],bool)
        ay,ax=np.array(mask.shape)//2+np.array(msg["origin"])
        # Include sufficient real-image support on both sides at a reflected edge.
        ry=max(ay,mask.shape[0]-1-ay); rx=max(ax,mask.shape[1]-1-ax)
        top,left=max(0,y-ry),max(0,x-rx)
        frame=frame[top:y+h+ry,left:x+w+rx]
        result=planes(mask,msg["ranks"],msg["origin"],msg["mode"])
        return result[:,y-top:y-top+h,x-left:x-left+w]
    out=planes(np.array(msg["mask"],bool),msg["ranks"],msg["origin"],msg["mode"])
    return out
