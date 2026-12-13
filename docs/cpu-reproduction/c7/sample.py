import hashlib, importlib.util, json, os, sys, time
from evaluate import card, sample
import numpy as np
from scipy import ndimage
from scipy.ndimage import _filters
name=sys.argv[1]
so='/diag/'+name+'/_nd_image.so'
spec=importlib.util.spec_from_file_location('_nd_image',so)
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
_filters._nd_image=module
rng=np.random.default_rng([card['seed'],1,31,0,0])
desc,buf=sample(1,'u8-3',rng)
msg=json.loads(desc)
frame=np.frombuffer(buf,dtype=msg['dtype']).reshape(msg['shape'])
mask=np.array(msg['mask'],dtype=bool)
times=[]
def run():
    return ndimage.rank_filter(frame,msg['ranks'][0],footprint=mask,mode=msg['mode'],origin=msg['origin'])
out=run()
for rep in range(24):
    start=time.perf_counter_ns()
    answer=run()
    times.append(time.perf_counter_ns()-start)
    assert np.array_equal(answer,out)
print(json.dumps(dict(name=name,input=hashlib.sha256(buf+desc).hexdigest(),output=hashlib.sha256(out.tobytes()).hexdigest(),shape=out.shape,dtype=str(out.dtype),ns=times)),file=sys.stderr,flush=True)
