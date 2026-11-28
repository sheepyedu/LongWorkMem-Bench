from pathlib import Path
from calendar_io import encode
from .codec import save

def emit(dest,head,events):
    dest=Path(dest);dest.mkdir(exist_ok=True,parents=True);out=[]
    for a,e in events:
        key=".".join([head,a,e["uid"],e["status"]])
        f=dest/(e["uid"]+".ics");f.write_text(encode([e]))
        out.append(dict(channel=a,key=key,file=str(f)))
    save(dest/"dispatch.json",out)
