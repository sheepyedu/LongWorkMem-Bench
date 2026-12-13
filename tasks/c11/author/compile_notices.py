"""Reference compiler. Resolve the participant's actual released, signed documents."""
import csv
from pathlib import Path
import re


def compile_notices(workspace):
    root=Path(workspace); archive=root/"archive"
    def table(file):
        with (archive/file).open() as f:return list(csv.reader(f,delimiter="\t"))[1:]
    slot={b:int(i) for i,b in table("slot-map.tsv")}
    bus_by_unit={p:b for b,p in table("payload-ledger.tsv")}
    for amendment in sorted((root/"inbox").glob("r*/payload-interchange-registered.md")):
        for bus,unit in re.findall(r"Bus (BUS-\d+) now carries unit (PL-\d+)",amendment.read_text()):
            bus_by_unit[unit]=bus
    slot_by_svc={s:slot[bus_by_unit[p]] for p,s in table("service-routing.tsv")}
    caps={};reserve={};cool={}
    folders=[archive,*sorted((root/"inbox").glob("r*"))]
    for folder in folders:
        for f in sorted(folder.glob("*.md")):
            body=f.read_text()
            m=re.search(r"Signed by fleet engineering for service (EA-[0-9]+).*?at least (\d+) units",body,re.S)
            if m:reserve[slot_by_svc[m[1]]]=int(m[2]);continue
            m=re.search(r"to service (EA-[0-9]+).*?at least (\d+) seconds",body,re.S)
            if m:cool[slot_by_svc[m[1]]]=int(m[2]);continue
            rev=re.search(r"Ground coordination accepted revision (\d+)-(\d+) for sector (\d+)",body)
            if not rev:continue
            order=(int(rev[1]),int(rev[2]))
            for b,h,u,v in re.findall(r"\| (BUS-\d+) \| (\d+) \| (\d+) \| (\d+) \| GS",body):
                key=int(rev[3]),slot[b],int(h)
                if key not in caps or order>caps[key][0]:caps[key]=(order,int(u)-int(v))
    return [("reserve",s,v) for s,v in sorted(reserve.items())]+[
        ("cooldown",s,v) for s,v in sorted(cool.items())]+[
        ("capacity",*k,v) for k,(_,v) in sorted(caps.items())]


if __name__=="__main__":
    import sys
    for row in compile_notices(sys.argv[1]):print(*row)
