"""Issue versioned fleet crosswalks and resolve dated operations notices for the host."""
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from functools import lru_cache
import random


DATES = ("2031-02-01","2031-03-01","2031-04-01","2031-05-01","2031-06-01")


def registry(seed=52961):
    rng=random.Random(seed)
    names=[f"BUS-{n:04d}" for n in rng.sample(range(1800,9800),120)]
    payloads=[f"PL-{n:03d}" for n in rng.sample(range(100,995),120)]
    contracts=[f"EA-{n:04d}" for n in rng.sample(range(1000,9999),120)]
    return tuple(zip(names,payloads,contracts))


def policy(stage, reg=None):
    if not 1<=stage<=5:raise ValueError("unknown service period")
    if reg is None:
        reg=list(registry())
        if stage>=4:
            b,p,c=reg[4];bb,pp,cc=reg[5]
            reg[4]=(b,pp,cc);reg[5]=(bb,p,c)
    # Notices attach to service contracts. Physical slot identity is resolved at dispatch.
    reserves={registry()[i][2]:3600+100*j for j,i in enumerate((4,17,39))}
    cooling={registry()[i][2]:95+15*j for j,i in enumerate((8,26))} if stage>=3 else {}
    return [(reserves.get(contract),cooling.get(contract)) for _,_,contract in reg]


def allocation(stage, number):
    sector=(number*7+stage)%18
    for k in range(8):
        slot=(number*11+stage*3+k*13)%120
        for hour in range(12):
            usable=16+(slot*3+hour*5+sector+stage)%38
            reserved=1+(number+hour+2*k)%7
            yield sector,slot,hour,usable,reserved


@lru_cache(maxsize=5)
def accepted_allocations(stage):
    caps={}
    for current in range(1,stage+1):
        count=86 if current==1 else 29 if current==3 else 30 if current==4 else 31
        for number in range(count):
            for g,slot,hour,usable,reserved in allocation(current,number):
                caps[g,slot,hour]=usable-reserved
    return caps


def effective(mission, stage, reg=None):
    changes=policy(stage,reg)
    fleet=[]
    for i,sat in enumerate(mission.fleet):
        reserve,thermal=changes[i];v=list(sat)
        if reserve is not None:v[2]=max(v[2],reserve)
        if thermal is not None:v[10]=max(v[10],thermal)
        fleet.append(tuple(v))
    caps=accepted_allocations(stage)
    windows=[]
    for w in mission.windows:
        if w[0]=="G":
            limit=caps.get((w[2],w[1],w[3]//3600),w[-1])
            w=(*w[:-1],min(w[-1],limit))
        windows.append(w)
    return replace(mission,fleet=tuple(fleet),windows=tuple(windows))


def write_register(directory,reg=None):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    reg=reg or registry()
    datasets=[("slot-map.tsv",("wire_slot","bus_plate"),[(i,b) for i,(b,_,_) in enumerate(reg)]),
              ("payload-ledger.tsv",("bus_plate","installed_unit"),[(b,p) for b,p,_ in reg]),
              ("service-routing.tsv",("installed_unit","service_contract"),[(p,c) for _,p,c in reg])]
    for name,head,rows in datasets:
        # The export order in each system follows its own keys.
        with (directory/name).open("w") as out:
            for row in [head,*sorted(rows)]:print(*row,sep="\t",file=out)


def issue(root,stage):
    """Release only this stage's records. Existing archive entries are immutable."""
    root=Path(root)
    reg=registry()
    folder=root/("archive" if stage==1 else f"inbox/r{stage}")
    folder.mkdir(parents=True,exist_ok=True)
    def put(name,body):
        path=folder/name
        if path.exists() and path.read_text()!=body:raise ValueError(f"archive collision {name}")
        path.write_text(body)
    if stage==1:
        write_register(folder)
        for j,index in enumerate((4,17,39)):
            contract=reg[index][2]
            put(f"engineering-notice-{210+j}.md",f"# Cell reserve acceptance {210+j}\n\nSigned by fleet engineering for service {contract}. Effective {DATES[0]} through supersession. Ageing-cell coast tests raised the in-flight energy reserve to at least {3600+100*j} units. All independent nominal limits remain in force. The notice follows the service assignment when its hardware mapping changes. Sister units retain their own documented reserve.\n")
    if stage==3:
        for j,index in enumerate((8,26)):
            put(f"change-order-{691+j}.md",f"# Laser head disposition {691+j}\n\nSigned by payload assurance and the duty controller. Applied from {DATES[2]} to service {reg[index][2]}. The prior thermal waiver ends at this handover. Require at least {95+15*j} seconds between the end of any outgoing transmission and the start of its successor. Preserve any longer nominal minimum. Companion spacecraft continue under their existing approvals.\n")
    if stage==4:
        put("payload-interchange-registered.md",f"# Installed-unit crosswalk amendment\n\nSigned reassignment from {DATES[3]}. Bus {reg[4][0]} now carries unit {reg[5][1]}. Bus {reg[5][0]} now carries unit {reg[4][1]}. Service contracts follow the installed payload, and the slot-to-bus ledger retains its original keys. This supersedes only these two installation rows for this and later releases.\n")
    start=date.fromisoformat(DATES[stage-1])
    target=92 if stage==1 else 31
    existing=6 if stage==1 else 2 if stage==3 else 1 if stage==4 else 0
    for n in range(target-existing):
        # Dispatch records refer to specific spacecraft, dates, services and contact availability.
        # Forecasts are advisory; signed amendments are the authority for hard operating limits.
        sector=(n*7+stage)%18
        indices=[(n*11+stage*3+k*13)%120 for k in range(8)]
        lines=[f"# Pass planning bulletin {stage}-{n+1:03d}","",
               f"Duty date {start+timedelta(days=n%27)}. Ground sector {sector:02d}.",
               "Use this bulletin to locate contact and maintenance records when interpreting late deliveries. "
               "An expected contact or repair does not supersede a signed operating limit.","",
               "| Bus plate | Forecast contact UTC | Duration (s) | Activity | Control-room observation |",
               "|---|---|---:|---|---|"]
        for k,i in enumerate(indices):
            bus,_,_=reg[i];minute=(n*37+k*67+sector*13)%720
            activity=("estuary turbidity","coral bleaching","flood crest","canopy change","lake ice")[i%5]
            note=("ground confirmation pending","routine payload clock correlation","carrier handoff planned",
                  "contact competes with another service","usable after eclipse exit","near end of reception shift")[((i+k)//3)%6]
            lines.append(f"| {bus} | {minute//60:02d}:{minute%60:02d} | {16+(i+sector)%32} | {activity} | {note} |")
        lines.extend(("", "## Signed reception allocation", "",
                      f"Ground coordination accepted revision {stage}-{n+1:03d} for sector {sector}. "
                      "For direct contacts in this allocation, use the lower of advertised units and usable units "
                      "minus protected units. UTC hour is measured at contact start. Apply the latest numbered "
                      "signed revision for the same bus, sector and hour; other cells retain their previous limit.",
                      "", "| Bus | UTC hour | Usable blocks | Protected blocks | Ground reservation |",
                      "|---|---:|---:|---:|---|"))
        for g,slot,hour,usable,reserved in allocation(stage,n):
            lines.append(f"| {reg[slot][0]} | {hour:02d} | {usable} | {reserved} | GS{g:02d}-{hour:02d}-{slot:03d} |")
        put(f"pass-{stage}-{n+1:03d}.md","\n".join(lines)+"\n")
